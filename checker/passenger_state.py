class PassengerStatus:
    """乘客状态枚举（使用简单的类属性模拟枚举，方便打印调试）"""
    UNRECEIVED = "UNRECEIVED"  # 尚未被调度器接收
    WAITING = "WAITING"  # 已被调度器接收，正在楼层等候
    INSIDE = "INSIDE"  # 已进入电梯轿厢
    DELIVERED = "DELIVERED"  # 已成功到达目标楼层 (OUT-S)


class Passenger:
    def __init__(self, person_id: int, from_floor: str, to_floor: str, weight: int, is_worker: bool = False):
        """
        初始化影子乘客
        :param person_id: 乘客唯一标识
        :param from_floor: 出发楼层
        :param to_floor: 目标楼层
        :param weight: 乘客体重（检修工人体重为 0，因为不给出）
        :param is_worker: 是否是检修工人 (HW6 新增)
        """
        self.person_id = person_id
        self.from_floor = from_floor
        self.to_floor = to_floor
        self.weight = weight
        self.is_worker = is_worker

        self.status = PassengerStatus.UNRECEIVED
        self.current_floor = from_floor  # 记录乘客当前的物理位置

        # HW6: 记录当前 RECEIVE 的电梯 ID（不再固定绑定）
        self.current_receive_elevator = None

    def handle_receive(self, elevator_id: int):
        """处理调度器派发指令 (RECEIVE)"""
        if self.is_worker:
            raise ValueError(f"[逻辑异常] 检修工人 {self.person_id} 不需要 RECEIVE！")

        if self.status == PassengerStatus.DELIVERED:
            raise ValueError(f"[逻辑异常] 乘客 {self.person_id} 已经到达终点，不能再被 RECEIVE！")

        if self.status == PassengerStatus.INSIDE:
            raise ValueError(f"[逻辑异常] 乘客 {self.person_id} 还在电梯里，不能被重新 RECEIVE！")

        if self.status == PassengerStatus.WAITING:
            raise ValueError(f"[逻辑异常] 乘客 {self.person_id} 上一次 RECEIVE 还未结束，不能重复 RECEIVE！")

        # HW6: 不再校验 elevator_id 是否等于 assigned_elevator_id
        self.status = PassengerStatus.WAITING
        self.current_receive_elevator = elevator_id

    def handle_in(self, elevator_id: int, floor: str):
        """处理乘客上车指令 (IN)"""
        if self.is_worker:
            # 检修工人进入电梯不需要 RECEIVE，直接检查位置
            if floor != self.current_floor:
                raise ValueError(
                    f"[物理异常] 检修工人 {self.person_id} 发生了瞬移！他应该在 {self.current_floor}，却在 {floor} 上车了！")
            self.status = PassengerStatus.INSIDE
            self.current_receive_elevator = elevator_id
            return

        if self.status == PassengerStatus.UNRECEIVED:
            raise ValueError(f"[逻辑异常] 乘客 {self.person_id} 尚未被 RECEIVE 就尝试进入电梯！")

        if self.status == PassengerStatus.INSIDE:
            raise ValueError(f"[逻辑异常] 乘客 {self.person_id} 已经在电梯内，触发了分身术重复 IN！")

        if self.status == PassengerStatus.DELIVERED:
            raise ValueError(f"[逻辑异常] 乘客 {self.person_id} 已经到达终点，又跑回电梯里了！")

        # HW6: 乘客只能进入当前 RECEIVE 的电梯
        if elevator_id != self.current_receive_elevator:
            raise ValueError(
                f"[乘车异常] 乘客 {self.person_id} 进错了电梯！进入了 {elevator_id}，应为 {self.current_receive_elevator}！")

        if floor != self.current_floor:
            raise ValueError(
                f"[物理异常] 乘客 {self.person_id} 发生了瞬移！他应该在 {self.current_floor}，却在 {floor} 上车了！")

        self.status = PassengerStatus.INSIDE

    def handle_out(self, elevator_id: int, floor: str, out_status: str):
        """处理乘客下车指令 (OUT)"""
        if self.status != PassengerStatus.INSIDE:
            raise ValueError(f"[逻辑异常] 乘客 {self.person_id} 不在电梯内，却触发了 OUT！")

        if self.is_worker:
            # 检修工人下车
            if out_status == 'S':
                if floor != self.to_floor:
                    raise ValueError(
                        f"[业务异常] 检修工人 {self.person_id} 宣称到达(OUT-S)，但下车楼层是 {floor}，目的地应是 {self.to_floor}！")
                self.status = PassengerStatus.DELIVERED
                self.current_floor = floor
            elif out_status == 'F':
                raise ValueError(f"[业务异常] 检修工人 {self.person_id} 不应触发 OUT-F！")
            return

        # HW6: 检查是否是当前 RECEIVE 的电梯
        if elevator_id != self.current_receive_elevator:
            raise ValueError(f"[乘车异常] 乘客 {self.person_id} 从错误的电梯 {elevator_id} 里钻了出来！")

        if out_status == 'S':  # OUT-S (到达目标楼层)
            if floor != self.to_floor:
                raise ValueError(
                    f"[业务异常] 乘客 {self.person_id} 宣称到达(OUT-S)，但他下车的楼层是 {floor}，目的地应是 {self.to_floor}！")

            self.status = PassengerStatus.DELIVERED
            self.current_floor = floor
            self.current_receive_elevator = None

        elif out_status == 'F':  # OUT-F (中途换乘下车)
            # HW6: 允许中途下车！乘客状态恢复为 UNRECEIVED，记录当前位置
            self.status = PassengerStatus.UNRECEIVED
            self.current_floor = floor
            self.current_receive_elevator = None

        else:
            raise ValueError(f"未知的 OUT 状态: {out_status}")

    def is_finished(self) -> bool:
        """检查乘客是否已走完完整生命周期"""
        return self.status == PassengerStatus.DELIVERED

    def __str__(self):
        return f"Passenger(id={self.person_id}, weight={self.weight}, from={self.from_floor}, to={self.to_floor}, status={self.status}, worker={self.is_worker})"
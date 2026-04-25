import config
from checker.parser import parse_line
from checker.passenger_state import Passenger
from checker.elevator_state import ElevatorState


class RuleValidator:
    def __init__(self, input_requests: list):
        """
        初始化规则裁判官 (HW7 版)
        :param input_requests: 包含所有输入请求的字典列表（含 type 字段区分 passenger/maint/update/recycle）
        """
        self.current_time = 0.0

        # 初始化 6 部主轿厢 + 6 部备用轿厢（备用初始在暗室中）
        self.elevators = {}
        for i in range(1, config.ELEVATOR_NUM + 1):
            self.elevators[i] = ElevatorState(i, is_backup=False)
        for i in range(1, config.BACKUP_ELEVATOR_NUM + 1):
            backup_id = i + config.BACKUP_ELEVATOR_OFFSET
            self.elevators[backup_id] = ElevatorState(backup_id, is_backup=True)

        # 建立同井配对关系
        for i in range(1, config.ELEVATOR_NUM + 1):
            backup_id = i + config.BACKUP_ELEVATOR_OFFSET
            self.elevators[i].paired_elevator = self.elevators[backup_id]
            self.elevators[backup_id].paired_elevator = self.elevators[i]

        # 根据真理名单，初始化影子乘客和检修工人
        self.passengers = {}
        self.workers = {}        # 检修工人字典 {worker_id: Passenger}
        self.maint_requests = {} # 检修请求 {elevator_id: maint_info}
        self.update_requests = {} # HW7: 改造请求 {elevator_id: update_info}
        self.recycle_requests = {} # HW7: 回收请求 {elevator_id: recycle_info}

        for req in input_requests:
            if req.get('type') == 'maint':
                # 检修请求：初始化检修工人
                worker_id = req['person_id']
                self.workers[worker_id] = Passenger(
                    person_id=worker_id,
                    from_floor="F1",
                    to_floor="F1",
                    weight=0,  # 体重不给出，保证小于载重
                    is_worker=True
                )
                self.maint_requests[req['elevator_id']] = {
                    'worker_id': worker_id,
                    'target_floor': req['target_floor'],
                    'time': req['time']
                }
            elif req.get('type') == 'update':
                # HW7: 双轿厢改造请求
                self.update_requests[req['elevator_id']] = {
                    'time': req['time']
                }
            elif req.get('type') == 'recycle':
                # HW7: 双轿厢回收请求
                self.recycle_requests[req['elevator_id']] = {
                    'time': req['time']
                }
            else:
                # 乘客请求
                p_id = req['person_id']
                self.passengers[p_id] = Passenger(
                    person_id=p_id,
                    from_floor=req['from_floor'],
                    to_floor=req['to_floor'],
                    weight=req['weight']
                )

    def validate_output(self, output_lines: list):
        """
        逐行审判输出数据 (HW7 版)
        """
        for raw_line in output_lines:
            parsed_data = parse_line(raw_line)
            if not parsed_data:
                continue

            # ================= 1. 全局时间倒流校验 =================
            line_time = parsed_data['time']
            if line_time < self.current_time - config.EPSILON:
                raise ValueError(
                    f"[时间倒流] 系统时间 {self.current_time:.4f}，输出却回退到了 {line_time:.4f}：{raw_line}")
            self.current_time = line_time

            action = parsed_data['action']

            try:
                # ================= 2. 路由与双向状态校验 =================
                if action == 'RECEIVE':
                    p_id = parsed_data['person_id']
                    e_id = parsed_data['elevator_id']

                    # 双向 RECEIVE 校验：人要知道自己被接管了，车要知道自己领到任务了
                    self._get_passenger(p_id).handle_receive(e_id)
                    self._get_elevator(e_id).handle_receive(line_time, p_id)

                elif action == 'ARRIVE':
                    e_id = parsed_data['elevator_id']
                    floor = parsed_data['floor']
                    elevator = self._get_elevator(e_id)
                    elevator.handle_arrive(line_time, floor)

                    # HW7: 双轿厢碰撞检测
                    self._check_collision(elevator)

                elif action == 'OPEN':
                    e_id = parsed_data['elevator_id']
                    floor = parsed_data['floor']
                    self._get_elevator(e_id).handle_open(line_time, floor)

                elif action == 'CLOSE':
                    e_id = parsed_data['elevator_id']
                    floor = parsed_data['floor']
                    self._get_elevator(e_id).handle_close(line_time, floor)

                elif action == 'IN':
                    p_id = parsed_data['person_id']
                    e_id = parsed_data['elevator_id']
                    floor = parsed_data['floor']

                    # 判断是普通乘客还是检修工人
                    if p_id in self.workers:
                        worker = self.workers[p_id]
                        worker.handle_in(e_id, floor)
                        elevator = self._get_elevator(e_id)
                        elevator.handle_in(line_time, p_id, floor, 0, is_worker=True)
                    else:
                        passenger = self._get_passenger(p_id)
                        elevator = self._get_elevator(e_id)
                        passenger.handle_in(e_id, floor)
                        elevator.handle_in(line_time, p_id, floor, passenger.weight, is_worker=False)

                elif action == 'OUT':
                    p_id = parsed_data['person_id']
                    e_id = parsed_data['elevator_id']
                    floor = parsed_data['floor']
                    out_status = parsed_data['status']

                    if p_id in self.workers:
                        worker = self.workers[p_id]
                        worker.handle_out(e_id, floor, out_status)
                        elevator = self._get_elevator(e_id)
                        elevator.handle_out(line_time, p_id, floor, 0, is_worker=True)
                    else:
                        passenger = self._get_passenger(p_id)
                        elevator = self._get_elevator(e_id)
                        passenger.handle_out(e_id, floor, out_status)
                        elevator.handle_out(line_time, p_id, floor, passenger.weight, is_worker=False)

                # ============ HW6: 检修相关动作 ============
                elif action == 'MAINT_ACCEPT':
                    e_id = parsed_data['elevator_id']
                    worker_id = parsed_data['worker_id']
                    target_floor = parsed_data['target_floor']
                    self._get_elevator(e_id).handle_maint_accept(line_time, worker_id, target_floor)

                elif action == 'MAINT1_BEGIN':
                    e_id = parsed_data['elevator_id']
                    elevator = self._get_elevator(e_id)

                    # MAINT1-BEGIN 强制结束该电梯所有 RECEIVE
                    self._force_cancel_receives(elevator)

                    elevator.handle_maint1_begin(line_time)

                elif action == 'MAINT2_BEGIN':
                    e_id = parsed_data['elevator_id']
                    self._get_elevator(e_id).handle_maint2_begin(line_time)

                elif action == 'MAINT_END':
                    e_id = parsed_data['elevator_id']
                    self._get_elevator(e_id).handle_maint_end(line_time)

                # ============ HW7 新增：双轿厢改造相关动作 ============
                elif action == 'UPDATE_ACCEPT':
                    e_id = parsed_data['elevator_id']
                    self._get_elevator(e_id).handle_update_accept(line_time)

                elif action == 'UPDATE_BEGIN':
                    e_id = parsed_data['elevator_id']
                    elevator = self._get_elevator(e_id)

                    # UPDATE-BEGIN 强制结束该主轿厢所有 RECEIVE
                    self._force_cancel_receives(elevator)

                    elevator.handle_update_begin(line_time)

                elif action == 'UPDATE_END':
                    e_id = parsed_data['elevator_id']
                    elevator = self._get_elevator(e_id)
                    elevator.handle_update_end(line_time)

                    # 激活备用轿厢：离开暗室
                    backup = elevator.paired_elevator
                    if backup:
                        backup.is_in_dark_room = False
                        backup.maint_state = ElevatorState.STATE_DOUBLE
                        backup.allowed_floors = set(config.BACKUP_CAR_FLOORS)
                        # 备用轿厢初始在 F1
                        backup.current_floor = "F1"

                # ============ HW7 新增：双轿厢回收相关动作 ============
                elif action == 'RECYCLE_ACCEPT':
                    e_id = parsed_data['elevator_id']
                    backup_elevator = self._get_elevator(e_id)

                    # RECYCLE-ACCEPT 发送给备用轿厢
                    backup_elevator.handle_recycle_accept(line_time)

                    # 主轿厢继续保持 DOUBLE 状态正常运行

                elif action == 'RECYCLE_BEGIN':
                    e_id = parsed_data['elevator_id']
                    backup_elevator = self._get_elevator(e_id)

                    # RECYCLE-BEGIN 强制结束备用轿厢所有 RECEIVE
                    self._force_cancel_receives(backup_elevator)

                    # 校验备用轿厢条件
                    if backup_elevator.current_floor != "F1":
                        raise ValueError(
                            f"[双轿厢违规] 备用轿厢 {e_id} 输出 RECYCLE-BEGIN 时必须在 F1 层，当前在 {backup_elevator.current_floor}！")
                    if backup_elevator.is_door_open:
                        raise ValueError(
                            f"[双轿厢违规] 备用轿厢 {e_id} 输出 RECYCLE-BEGIN 时必须处于关门状态！")
                    if backup_elevator.passengers:
                        raise ValueError(
                            f"[双轿厢违规] 备用轿厢 {e_id} 输出 RECYCLE-BEGIN 时轿厢内还有乘客: {backup_elevator.passengers}！")
                    if backup_elevator.active_receives:
                        raise ValueError(
                            f"[双轿厢违规] 备用轿厢 {e_id} 输出 RECYCLE-BEGIN 时还有未结束的 RECEIVE: {backup_elevator.active_receives}！")

                    backup_elevator.handle_recycle_begin(line_time)

                    # 主轿厢在 RECYCLE 期间继续正常运行（可 RECEIVE、可在 F2 以上移动）
                    # 不对主轿厢施加位置/状态约束

                elif action == 'RECYCLE_END':
                    e_id = parsed_data['elevator_id']
                    backup_elevator = self._get_elevator(e_id)
                    backup_elevator.handle_recycle_end(line_time)

                    # 备用轿厢回到暗室
                    backup_elevator.is_in_dark_room = True
                    backup_elevator.allowed_floors = set(config.VALID_FLOORS)

                    # 主轿厢恢复正常单轿厢模式
                    main_elevator = backup_elevator.paired_elevator
                    if main_elevator:
                        main_elevator.maint_state = ElevatorState.STATE_NORMAL
                        main_elevator.allowed_floors = set(config.VALID_FLOORS)

            except Exception as e:
                raise RuntimeError(f"❌ 校验失败！在处理行 '{raw_line}' 时被拦截：\n{str(e)}")

        # ================= 3. 终局大清算 =================
        self._final_check()

    def _get_passenger(self, p_id: int) -> Passenger:
        if p_id not in self.passengers:
            raise ValueError(f"[幽灵乘客] 出现了一个输入数据中根本不存在的乘客 ID: {p_id}")
        return self.passengers[p_id]

    def _get_elevator(self, e_id: int) -> ElevatorState:
        if e_id not in self.elevators:
            raise ValueError(f"[异次元电梯] 出现了一个非法的电梯 ID: {e_id}")
        return self.elevators[e_id]

    def _force_cancel_receives(self, elevator: ElevatorState):
        """强制结束该电梯所有未完成的 RECEIVE（乘客状态重置为 UNRECEIVED）"""
        e_id = elevator.elevator_id
        for p_id, passenger in self.passengers.items():
            if (not passenger.is_worker
                    and passenger.status == 'WAITING'
                    and passenger.current_receive_elevator == e_id):
                passenger.status = 'UNRECEIVED'
                passenger.current_receive_elevator = None

                # 同步从电梯的活动接收池中删除该乘客
                if p_id in elevator.active_receives:
                    elevator.active_receives.remove(p_id)

    def _check_collision(self, elevator: ElevatorState):
        """HW7: 双轿厢碰撞检测——同井两轿厢不能同时处于同一楼层"""
        paired = elevator.paired_elevator
        if paired is None or paired.is_in_dark_room:
            return  # 暗室中的轿厢不参与碰撞检测

        if elevator.current_floor == paired.current_floor:
            raise ValueError(
                f"[双轿厢碰撞] 电梯 {elevator.elevator_id} 和电梯 {paired.elevator_id} "
                f"同时处于 {elevator.current_floor} 层！发生碰撞！")

    def _final_check(self):
        # 检查所有普通乘客是否已送达
        for p_id, passenger in self.passengers.items():
            if not passenger.is_finished():
                raise ValueError(
                    f"[人员遗失] 运行结束，但乘客 {p_id} 被抛弃在半路！当前状态: {passenger.status}，位置: {passenger.current_floor}")

        # 检查所有检修工人是否已完成（回到 F1）
        for w_id, worker in self.workers.items():
            if not worker.is_finished():
                raise ValueError(
                    f"[工人遗失] 运行结束，但检修工人 {w_id} 未完成！当前状态: {worker.status}，位置: {worker.current_floor}")

        # 检查所有电梯终态
        for e_id, elevator in self.elevators.items():
            # 跳过仍在暗室中且从未被激活的备用轿厢
            if elevator.is_backup and elevator.is_in_dark_room:
                continue

            if elevator.is_door_open:
                raise ValueError(f"[安全隐患] 运行结束，电梯 {e_id} 的门还没关就下班了！")
            if elevator.passengers:
                raise ValueError(f"[人员被困] 运行结束，电梯 {e_id} 里居然还关着人！人员名单: {elevator.passengers}")
            if elevator.maint_worker_inside:
                raise ValueError(f"[工人被困] 运行结束，电梯 {e_id} 里还困着检修工人！")
            if elevator.maint_state not in (ElevatorState.STATE_NORMAL, ElevatorState.STATE_DOUBLE):
                raise ValueError(f"[状态异常] 运行结束，电梯 {e_id} 的状态不是 NORMAL/DOUBLE（当前: {elevator.maint_state}）！")
import config


class ElevatorState:
    """电梯状态枚举（HW7: 含检修 + 双轿厢改造/回收）"""
    # 检修相关状态
    STATE_NORMAL = "NORMAL"
    STATE_REP_ACCEPT = "REP_ACCEPT"
    STATE_REPAIR = "REPAIR"
    STATE_TEST = "TEST"
    # 双轿厢改造相关状态 (HW7 新增)
    STATE_UP_ACCEPT = "UP_ACCEPT"
    STATE_UPDATE = "UPDATE"
    STATE_DOUBLE = "DOUBLE"
    # 双轿厢回收相关状态 (HW7 新增)
    STATE_REC_ACCEPT = "REC_ACCEPT"
    STATE_RECYCLE = "RECYCLE"

    def __init__(self, elevator_id: int, is_backup: bool = False):
        self.elevator_id = elevator_id
        self.is_backup = is_backup

        # 电梯井编号 (1-6)
        if is_backup:
            self.shaft_id = elevator_id - config.BACKUP_ELEVATOR_OFFSET
        else:
            self.shaft_id = elevator_id

        # 物理状态
        self.current_floor = "F1"
        self.is_door_open = False

        # 载重与乘客
        self.current_weight = 0
        self.passengers = set()  # 仅含普通乘客 ID

        # 时空状态追踪
        self.last_move_time = 0.0
        self.last_open_time = 0.0

        # RECEIVE 追踪
        self.active_receives = set()

        # ============ 检修状态机 ============
        self.maint_state = self.STATE_NORMAL
        self.current_move_speed = config.MOVE_TIME_MIN  # 当前移动速度

        # 检修相关追踪
        self.maint_accept_time = None     # MAINT-ACCEPT 时刻
        self.maint1_begin_time = None     # MAINT1-BEGIN 时刻
        self.maint_worker_id = None       # 当前检修工人 ID
        self.maint_target_floor = None    # 验收目标楼层
        self.maint_worker_inside = False  # 检修工人是否在电梯内

        # TEST 状态路径追踪
        self.test_phase = None            # "going_to_target" / "returning_to_f1" / "done"
        self.test_open_count = 0          # TEST 状态下开门次数

        # ============ HW7 新增：双轿厢状态追踪 ============
        self.is_in_dark_room = is_backup  # 备用轿厢初始在暗室中
        self.paired_elevator = None       # 同井另一轿厢的引用（在 RuleValidator 中设置）

        # 双轿厢改造追踪
        self.update_accept_time = None    # UPDATE-ACCEPT 时刻
        self.update_begin_time = None     # UPDATE-BEGIN 时刻

        # 双轿厢回收追踪
        self.recycle_accept_time = None   # RECYCLE-ACCEPT 时刻
        self.recycle_begin_time = None    # RECYCLE-BEGIN 时刻

        # 是否收到了 MAINT/UPDATE/RECYCLE 指令（用于放宽 RECEIVE 移动约束）
        self.has_pending_command = False

        # 当前允许到达的楼层集合
        self.allowed_floors = set(config.VALID_FLOORS)

    def _is_move_allowed_without_receive(self):
        """判断电梯是否在无 RECEIVE 的情况下仍可移动"""
        # 收到 MAINT/UPDATE/RECYCLE 请求后允许移动
        if self.has_pending_command:
            return True
        # 检修相关状态 (TEST / REP_ACCEPT) 允许移动
        if self.maint_state in (self.STATE_TEST, self.STATE_REP_ACCEPT):
            return True
        # 双轿厢改造前置状态 (UP_ACCEPT) 允许移动
        if self.maint_state == self.STATE_UP_ACCEPT:
            return True
        # 【勘误对齐】双轿厢状态 (DOUBLE / REC_ACCEPT / RECYCLE) 下，
        # 可以不受 RECEIVE 约束从换乘层 F2 移动一层离开换乘层。
        # 但 ARRIVE 时电梯仍需处在上述三个状态中。
        if (self.maint_state in (self.STATE_DOUBLE, self.STATE_REC_ACCEPT, self.STATE_RECYCLE)
                and self.current_floor == config.TRANSFER_FLOOR):
            return True
        return False

    def handle_receive(self, time: float, person_id: int):
        """处理调度分配给该电梯的 RECEIVE 动作"""
        # 检修期间（REPAIR/TEST）禁止 RECEIVE
        if self.maint_state in (self.STATE_REPAIR, self.STATE_TEST):
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 正在检修（状态: {self.maint_state}），禁止 RECEIVE 乘客 {person_id}！")

        # HW7: UPDATE/RECYCLE 期间禁止 RECEIVE
        if self.maint_state in (self.STATE_UPDATE, self.STATE_RECYCLE):
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 正在改造/回收（状态: {self.maint_state}），禁止 RECEIVE 乘客 {person_id}！")

        # HW7: 暗室中的备用轿厢禁止 RECEIVE
        if self.is_in_dark_room:
            raise ValueError(
                f"[双轿厢违规] 备用轿厢 {self.elevator_id} 处于暗室中，禁止 RECEIVE 乘客 {person_id}！")

        if person_id in self.active_receives:
            raise ValueError(
                f"[RECEIVE 异常] 乘客 {person_id} 的上一次 RECEIVE 还未结束，电梯 {self.elevator_id} 不能重复 RECEIVE！")
        self.active_receives.add(person_id)

    def handle_arrive(self, time: float, floor: str):
        if self.is_door_open:
            raise ValueError(f"[危险动作] 电梯 {self.elevator_id} 敞开着门就在移动！")

        # 暗室中的电梯禁止移动
        if self.is_in_dark_room:
            raise ValueError(f"[双轿厢违规] 备用轿厢 {self.elevator_id} 在暗室中不能移动！")

        # REPAIR 状态禁止移动
        if self.maint_state == self.STATE_REPAIR:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 在 REPAIR 状态下禁止移动！")

        # UPDATE 静默期禁止移动
        if self.maint_state == self.STATE_UPDATE:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 在 UPDATE 状态下禁止移动！")

        # 【勘误对齐】RECYCLE 静默期：原则上禁止移动，但允许从换乘层 F2 移动一层离开
        if self.maint_state == self.STATE_RECYCLE:
            if self.current_floor != config.TRANSFER_FLOOR:
                raise ValueError(
                    f"[双轿厢违规] 电梯 {self.elevator_id} 在 RECYCLE 状态下禁止移动（除非从换乘层离开）！")

        # RECEIVE 约束校验
        if not self.active_receives and not self._is_move_allowed_without_receive():
            raise ValueError(
                f"[幽灵电梯] 违反 RECEIVE 约束！电梯 {self.elevator_id} 在没有任何未完成任务的情况下发生移动！")

        old_idx = config.FLOOR_TO_INDEX[self.current_floor]
        new_idx = config.FLOOR_TO_INDEX[floor]
        if abs(new_idx - old_idx) != 1:
            raise ValueError(f"[物理异常] 电梯 {self.elevator_id} 发生瞬移！从 {self.current_floor} 直接到了 {floor}！")

        # 楼层范围校验
        if floor not in self.allowed_floors:
            raise ValueError(
                f"[楼层越界] 电梯 {self.elevator_id} 试图到达 {floor}，但当前允许范围为 {sorted(self.allowed_floors, key=lambda f: config.FLOOR_TO_INDEX[f])}！")

        # 使用当前移动速度校验时间（NORMAL=0.4s, TEST=0.2s）
        time_diff = time - self.last_move_time
        if time_diff < self.current_move_speed - config.EPSILON:
            raise ValueError(
                f"[时间异常] 电梯 {self.elevator_id} 移动超速！耗时 {time_diff:.4f}s，最小要求 {self.current_move_speed}s")

        self.current_floor = floor
        self.last_move_time = time

    def handle_open(self, time: float, floor: str):
        if self.is_door_open:
            raise ValueError(f"[逻辑异常] 电梯 {self.elevator_id} 的门已经是开着的，重复执行 OPEN！")
        if floor != self.current_floor:
            raise ValueError(f"[物理异常] 电梯 {self.elevator_id} 当前在 {self.current_floor}，却在 {floor} 宣布开门！")

        # 暗室中的电梯禁止开门
        if self.is_in_dark_room:
            raise ValueError(f"[双轿厢违规] 备用轿厢 {self.elevator_id} 在暗室中不能开门！")

        # REPAIR / UPDATE / RECYCLE 状态禁止开门
        if self.maint_state in (self.STATE_REPAIR, self.STATE_UPDATE, self.STATE_RECYCLE):
            raise ValueError(f"[状态违规] 电梯 {self.elevator_id} 在 {self.maint_state} 状态下禁止开门！")

        # TEST 状态下只能在 F1 层开门，且只能开门一次
        if self.maint_state == self.STATE_TEST:
            if floor != "F1":
                raise ValueError(f"[检修违规] 电梯 {self.elevator_id} 在 TEST 状态下只能在 F1 层开门，当前在 {floor}！")
            self.test_open_count += 1
            if self.test_open_count > 1:
                raise ValueError(f"[检修违规] 电梯 {self.elevator_id} 在 TEST 状态下只能开门一次！")

        self.is_door_open = True
        self.last_open_time = time

    def handle_close(self, time: float, floor: str):
        if not self.is_door_open:
            raise ValueError(f"[逻辑异常] 电梯 {self.elevator_id} 的门没开，却执行了 CLOSE！")
        if floor != self.current_floor:
            raise ValueError(f"[物理异常] 电梯 {self.elevator_id} 在 {self.current_floor} 开门，却在 {floor} 关门！")

        time_diff = time - self.last_open_time
        if time_diff < config.DOOR_OPEN_CLOSE_MIN - config.EPSILON:
            raise ValueError(f"[时间异常] 电梯 {self.elevator_id} 关门太快夹到人了！仅维持了 {time_diff:.4f}s！")

        # 关门瞬间进行载重校验
        if self.current_weight > config.MAX_WEIGHT_LIMIT:
            raise ValueError(f"[超载异常] 电梯 {self.elevator_id} 关门时超重！当前载重 {self.current_weight}kg！")

        self.is_door_open = False
        self.last_move_time = time

    def handle_in(self, time: float, person_id: int, floor: str, weight: int, is_worker: bool = False):
        if not self.is_door_open:
            raise ValueError(f"[危险穿墙] 电梯 {self.elevator_id} 门没开，乘客 {person_id} 钻进去了！")
        if floor != self.current_floor:
            raise ValueError(f"[物理异常] 电梯在 {self.current_floor}，乘客 {person_id} 却在 {floor} 上了车！")

        if is_worker:
            # 检修工人进电梯：必须在 REP_ACCEPT 状态、F1 层、轿厢内无普通乘客
            if self.maint_state != self.STATE_REP_ACCEPT:
                raise ValueError(
                    f"[检修违规] 检修工人 {person_id} 试图进入电梯 {self.elevator_id}，但电梯不在 REP_ACCEPT 状态！")
            if floor != "F1":
                raise ValueError(
                    f"[检修违规] 检修工人 {person_id} 必须在 F1 层进入电梯，当前在 {floor}！")
            if self.passengers:
                raise ValueError(
                    f"[检修违规] 检修工人 {person_id} 进入电梯 {self.elevator_id} 时，轿厢内还有普通乘客: {self.passengers}！")
            self.maint_worker_inside = True
        else:
            # 普通乘客进电梯
            if person_id in self.passengers:
                raise ValueError(f"[分身术] 乘客 {person_id} 已经在电梯里了！")

            # 进电梯的乘客必须拥有合法的 RECEIVE 授权
            if person_id not in self.active_receives:
                raise ValueError(f"[乘车违规] 乘客 {person_id} 尚未被电梯 {self.elevator_id} RECEIVE 就强行进舱！")

            # TEST 状态下普通乘客不能进入
            if self.maint_state == self.STATE_TEST:
                raise ValueError(
                    f"[检修违规] 电梯 {self.elevator_id} 在 TEST 状态下禁止普通乘客 {person_id} 进入！")

            self.passengers.add(person_id)
            self.current_weight += weight

    def handle_out(self, time: float, person_id: int, floor: str, weight: int, is_worker: bool = False):
        if not self.is_door_open:
            raise ValueError(f"[危险穿墙] 电梯 {self.elevator_id} 门没开，乘客 {person_id} 撞碎玻璃跳出来了！")
        if floor != self.current_floor:
            raise ValueError(f"[物理异常] 电梯停在 {self.current_floor}，乘客却在 {floor} 下车！")

        if is_worker:
            if not self.maint_worker_inside:
                raise ValueError(f"[幽灵工人] 检修工人 {person_id} 不在电梯 {self.elevator_id} 内却试图下车！")
            self.maint_worker_inside = False
        else:
            if person_id not in self.passengers:
                raise ValueError(f"[幽灵乘客] 电梯里没有乘客 {person_id}，他却下车了！")

            self.passengers.remove(person_id)
            self.current_weight -= weight

            # 不论是中途下车还是到达终点下车，均视为本次 RECEIVE 结束
            if person_id in self.active_receives:
                self.active_receives.remove(person_id)

    # ============ 检修状态机处理 ============

    def handle_maint_accept(self, time: float, worker_id: int, target_floor: str):
        """处理 MAINT-ACCEPT：NORMAL → REP_ACCEPT"""
        if self.maint_state != self.STATE_NORMAL:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 收到检修指令时不在 NORMAL 状态（当前: {self.maint_state}）！")

        self.maint_state = self.STATE_REP_ACCEPT
        self.maint_accept_time = time
        self.maint_worker_id = worker_id
        self.maint_target_floor = target_floor
        self.has_pending_command = True

    def handle_maint1_begin(self, time: float):
        """处理 MAINT1-BEGIN：REP_ACCEPT → REPAIR"""
        if self.maint_state != self.STATE_REP_ACCEPT:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT1-BEGIN 时不在 REP_ACCEPT 状态！")

        # 必须在 F1 层
        if self.current_floor != "F1":
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT1-BEGIN 时必须在 F1 层，当前在 {self.current_floor}！")

        # 必须处于关门状态
        if self.is_door_open:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT1-BEGIN 时必须处于关门状态！")

        # 轿厢内不能有普通乘客
        if self.passengers:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT1-BEGIN 时轿厢内还有普通乘客: {self.passengers}！")

        # 检修工必须在电梯内
        if not self.maint_worker_inside:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT1-BEGIN 时检修工人不在电梯内！")

        # 所有 RECEIVE 必须已结束
        if self.active_receives:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT1-BEGIN 时还有未结束的 RECEIVE: {self.active_receives}！")

        self.maint_state = self.STATE_REPAIR
        self.maint1_begin_time = time

    def handle_maint2_begin(self, time: float):
        """处理 MAINT2-BEGIN：REPAIR → TEST"""
        if self.maint_state != self.STATE_REPAIR:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT2-BEGIN 时不在 REPAIR 状态！")

        # 部件检修至少等待 1s
        time_diff = time - self.maint1_begin_time
        if time_diff < config.MAINT_REPAIR_MIN_WAIT - config.EPSILON:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 部件检修时间不足！仅等待了 {time_diff:.4f}s，最少需要 {config.MAINT_REPAIR_MIN_WAIT}s！")

        self.maint_state = self.STATE_TEST
        self.current_move_speed = config.MAINT_TEST_SPEED  # 切换到验收速度 0.2s/层
        self.test_phase = "going_to_target"
        self.test_open_count = 0

    def handle_maint_end(self, time: float):
        """处理 MAINT-END：TEST → NORMAL"""
        if self.maint_state != self.STATE_TEST:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT-END 时不在 TEST 状态！")

        # 必须在 F1 层
        if self.current_floor != "F1":
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT-END 时必须在 F1 层，当前在 {self.current_floor}！")

        # 必须处于关门状态
        if self.is_door_open:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT-END 时必须处于关门状态！")

        # 检修工人必须已经下车
        if self.maint_worker_inside:
            raise ValueError(
                f"[检修违规] 电梯 {self.elevator_id} 输出 MAINT-END 时检修工人还在电梯内！")

        # 检修响应时间校验
        response_time = time - self.maint_accept_time
        if response_time > config.MAINT_MAX_RESPONSE_TIME + config.EPSILON:
            raise ValueError(
                f"[检修超时] 电梯 {self.elevator_id} 检修响应时间 {response_time:.4f}s 超过上限 {config.MAINT_MAX_RESPONSE_TIME}s！")

        # 恢复正常状态
        self.maint_state = self.STATE_NORMAL
        self.current_move_speed = config.MOVE_TIME_MIN  # 恢复正常速度 0.4s/层
        self.maint_accept_time = None
        self.maint1_begin_time = None
        self.maint_worker_id = None
        self.maint_target_floor = None
        self.test_phase = None
        self.test_open_count = 0
        self.has_pending_command = False

    # ============ HW7 新增：双轿厢改造状态机处理 ============

    def handle_update_accept(self, time: float):
        """处理 UPDATE-ACCEPT：NORMAL → UP_ACCEPT（针对主轿厢）"""
        if self.maint_state != self.STATE_NORMAL:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 收到改造指令时不在 NORMAL 状态（当前: {self.maint_state}）！")
        if self.is_backup:
            raise ValueError(
                f"[双轿厢违规] 备用轿厢 {self.elevator_id} 不能接收 UPDATE-ACCEPT！")

        self.maint_state = self.STATE_UP_ACCEPT
        self.update_accept_time = time
        self.has_pending_command = True

    def handle_update_begin(self, time: float):
        """处理 UPDATE-BEGIN：UP_ACCEPT → UPDATE（主轿厢必须在F3层、关门、无乘客、RECEIVE全部结束）"""
        if self.maint_state != self.STATE_UP_ACCEPT:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 输出 UPDATE-BEGIN 时不在 UP_ACCEPT 状态！")

        # 必须在 F3 层
        if self.current_floor != config.UPDATE_STAGING_FLOOR:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 输出 UPDATE-BEGIN 时必须在 {config.UPDATE_STAGING_FLOOR} 层，当前在 {self.current_floor}！")

        # 必须处于关门状态
        if self.is_door_open:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 输出 UPDATE-BEGIN 时必须处于关门状态！")

        # 轿厢内不能有普通乘客
        if self.passengers:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 输出 UPDATE-BEGIN 时轿厢内还有乘客: {self.passengers}！")

        # 所有 RECEIVE 必须已结束
        if self.active_receives:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 输出 UPDATE-BEGIN 时还有未结束的 RECEIVE: {self.active_receives}！")

        self.maint_state = self.STATE_UPDATE
        self.update_begin_time = time

    def handle_update_end(self, time: float):
        """处理 UPDATE-END：UPDATE → DOUBLE（等待≥1s）"""
        if self.maint_state != self.STATE_UPDATE:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 输出 UPDATE-END 时不在 UPDATE 状态！")

        # 改造至少等待 1s
        time_diff = time - self.update_begin_time
        if time_diff < config.UPDATE_STOP_TIME - config.EPSILON:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 改造时间不足！仅等待了 {time_diff:.4f}s，最少需要 {config.UPDATE_STOP_TIME}s！")

        # 改造响应时间校验
        response_time = time - self.update_accept_time
        if response_time > config.UPDATE_MAX_RESPONSE_TIME + config.EPSILON:
            raise ValueError(
                f"[双轿厢超时] 电梯 {self.elevator_id} 改造响应时间 {response_time:.4f}s 超过上限 {config.UPDATE_MAX_RESPONSE_TIME}s！")

        # 进入双轿厢模式
        self.maint_state = self.STATE_DOUBLE
        self.allowed_floors = set(config.MAIN_CAR_FLOORS_DOUBLE)
        self.update_accept_time = None
        self.update_begin_time = None
        self.has_pending_command = False

    # ============ HW7 新增：双轿厢回收状态机处理 ============

    def handle_recycle_accept(self, time: float):
        """处理 RECYCLE-ACCEPT：DOUBLE → REC_ACCEPT（针对备用轿厢）"""
        if self.maint_state != self.STATE_DOUBLE:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 收到回收指令时不在 DOUBLE 状态（当前: {self.maint_state}）！")

        self.maint_state = self.STATE_REC_ACCEPT
        self.recycle_accept_time = time
        self.has_pending_command = True

    def handle_recycle_begin(self, time: float):
        """处理 RECYCLE-BEGIN：REC_ACCEPT → RECYCLE (备用轿厢在F1、关门、无乘客、RECEIVE全部结束)"""
        if self.maint_state != self.STATE_REC_ACCEPT:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id}(备用轿厢) 输出 RECYCLE-BEGIN 时不在 REC_ACCEPT 状态！")

        self.maint_state = self.STATE_RECYCLE
        self.recycle_begin_time = time

    def handle_recycle_end(self, time: float):
        """处理 RECYCLE-END：RECYCLE → NORMAL（等待≥1s）"""
        if self.maint_state != self.STATE_RECYCLE:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 输出 RECYCLE-END 时不在 RECYCLE 状态！")

        # 回收至少等待 1s
        time_diff = time - self.recycle_begin_time
        if time_diff < config.RECYCLE_STOP_TIME - config.EPSILON:
            raise ValueError(
                f"[双轿厢违规] 电梯 {self.elevator_id} 回收时间不足！仅等待了 {time_diff:.4f}s，最少需要 {config.RECYCLE_STOP_TIME}s！")

        # 回收响应时间校验
        response_time = time - self.recycle_accept_time
        if response_time > config.RECYCLE_MAX_RESPONSE_TIME + config.EPSILON:
            raise ValueError(
                f"[双轿厢超时] 电梯 {self.elevator_id} 回收响应时间 {response_time:.4f}s 超过上限 {config.RECYCLE_MAX_RESPONSE_TIME}s！")

        # 恢复正常状态
        self.maint_state = self.STATE_NORMAL
        self.recycle_accept_time = None
        self.recycle_begin_time = None
        self.has_pending_command = False
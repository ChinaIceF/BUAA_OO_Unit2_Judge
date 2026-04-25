import random
import config


# ==========================================
# 生成策略枚举
# ==========================================
STRATEGY_NORMAL = "normal"            # 均衡策略：少量改造 + 少量检修 + 正常乘客
STRATEGY_HEAVY_UPDATE = "heavy_update" # 极端策略：大量改造
STRATEGY_HEAVY_MAINT = "heavy_maint"   # 极端策略：大量检修
STRATEGY_MIXED_ALL = "mixed_all"       # 极端策略：改造+检修+回收混合
STRATEGY_PURE_PASSENGER = "pure_passenger"  # 纯乘客，无特殊指令
STRATEGY_RAPID_UPDATE_RECYCLE = "rapid_ur"  # 极端策略：快速改造+回收

ALL_STRATEGIES = [
    STRATEGY_NORMAL,
    STRATEGY_HEAVY_UPDATE,
    STRATEGY_HEAVY_MAINT,
    STRATEGY_MIXED_ALL,
    STRATEGY_PURE_PASSENGER,
    STRATEGY_RAPID_UPDATE_RECYCLE,
]


def generate_test_data(request_count: int = None, strategy: str = None) -> tuple:
    """
    生成随机合法的 HW7 电梯请求数据（包含乘客请求、检修请求、改造/回收请求）
    :param request_count: 指定生成的总指令数量，不指定则在合法范围内随机
    :param strategy: 生成策略，None 则随机选择
    :return: (raw_lines_list, structured_requests_list)
    """
    if strategy is None:
        strategy = random.choice(ALL_STRATEGIES)

    if request_count is None:
        request_count = random.randint(config.MIN_REQUEST_COUNT, config.MAX_REQUEST_COUNT)

    raw_lines = []
    structured_requests = []

    # 指导书互测限制：第一条指令的投喂时间在 1s 或 1s 以后
    current_time = 1.0

    # 全局 ID 池（乘客请求和检修请求共享 ID 池，保证唯一）
    next_id = 1

    # ============ 检修状态追踪 ============
    maintained_elevators = set()
    last_command_time = {}  # 每部电梯上次 MAINT/UPDATE/RECYCLE 指令时间

    # ============ 双轿厢状态追踪 (HW7) ============
    updated_elevators = set()    # 已改造的电梯 (主轿厢 ID)
    recycled_elevators = set()   # 已回收的电梯 (主轿厢 ID)
    pending_recycle = set()      # 已改造但未回收的电梯 (需要生成 RECYCLE)

    # ============ 根据策略决定指令分配 ============
    if strategy == STRATEGY_PURE_PASSENGER:
        maint_count = 0
        update_count = 0
    elif strategy == STRATEGY_HEAVY_MAINT:
        maint_count = min(config.ELEVATOR_NUM, random.randint(3, 6))
        update_count = 0
    elif strategy == STRATEGY_HEAVY_UPDATE:
        maint_count = 0
        update_count = random.randint(3, 6)
    elif strategy == STRATEGY_MIXED_ALL:
        maint_count = random.randint(1, 3)
        update_count = random.randint(1, 3)
    elif strategy == STRATEGY_RAPID_UPDATE_RECYCLE:
        maint_count = 0
        update_count = random.randint(2, 4)
    else:  # STRATEGY_NORMAL
        max_maint = min(config.ELEVATOR_NUM, request_count // 5)
        maint_count = random.randint(0, max(0, max_maint))
        update_count = random.randint(0, min(3, request_count // 5))

    # 保证不超过电梯数量
    maint_count = min(maint_count, config.ELEVATOR_NUM)
    update_count = min(update_count, config.ELEVATOR_NUM)

    # 选择哪些电梯做检修，哪些做改造（互不冲突更简单，但也允许重叠——只要间隔足够）
    all_elevator_ids = list(range(1, config.ELEVATOR_NUM + 1))
    random.shuffle(all_elevator_ids)

    maint_target_elevators = []
    update_target_elevators = []

    # 分配电梯：优先分配不重叠的
    available = list(all_elevator_ids)
    for _ in range(update_count):
        if available:
            eid = available.pop()
            update_target_elevators.append(eid)
    for _ in range(maint_count):
        if available:
            eid = available.pop()
            maint_target_elevators.append(eid)

    # ============ 预规划指令时间线 ============
    # 先放 UPDATE 指令，然后穿插 MAINT 和乘客，最后放 RECYCLE

    planned_commands = []  # [(time, type, data), ...]

    # 规划 UPDATE 指令（早期投入）
    update_time = current_time
    for eid in update_target_elevators:
        planned_commands.append((update_time, 'update', {'elevator_id': eid}))
        last_command_time[eid] = update_time
        update_time += round(random.uniform(0.5, 2.0), 1)

    # 规划 MAINT 指令（中期投入）
    maint_time = max(update_time + 1.0, current_time + 2.0) if update_target_elevators else current_time + 1.0
    for eid in maint_target_elevators:
        # 确保间隔 8s
        if eid in last_command_time:
            maint_time = max(maint_time, last_command_time[eid] + config.COMMAND_MIN_INTERVAL)
        planned_commands.append((maint_time, 'maint', {
            'elevator_id': eid,
            'target_floor': random.choice(config.MAINT_TARGET_FLOORS)
        }))
        last_command_time[eid] = maint_time
        maint_time += round(random.uniform(0.5, 2.0), 1)

    # 规划 RECYCLE 指令（后期投入，每个 UPDATE 都需要一个 RECYCLE）
    recycle_time = max(
        max((t for t, _, _ in planned_commands), default=current_time) + 10.0,
        current_time + 15.0
    )
    if strategy == STRATEGY_RAPID_UPDATE_RECYCLE:
        recycle_time = max(
            max((t for t, _, _ in planned_commands), default=current_time) + 8.5,
            current_time + 10.0
        )

    for eid in update_target_elevators:
        backup_id = eid + config.BACKUP_ELEVATOR_OFFSET
        # 确保间隔 8s
        if eid in last_command_time:
            recycle_time = max(recycle_time, last_command_time[eid] + config.COMMAND_MIN_INTERVAL)
        planned_commands.append((recycle_time, 'recycle', {'elevator_id': backup_id, 'main_id': eid}))
        last_command_time[eid] = recycle_time
        recycle_time += round(random.uniform(0.5, 2.0), 1)

    # 按时间排序所有预规划的命令
    planned_commands.sort(key=lambda x: x[0])

    # ============ 生成最终指令序列 ============
    cmd_idx = 0  # 下一个待插入的预规划命令索引
    generated_count = 0

    while generated_count < request_count and current_time < config.LATEST_REQUEST_TIME_S:
        # 检查是否应该插入预规划指令
        if cmd_idx < len(planned_commands):
            cmd_time, cmd_type, cmd_data = planned_commands[cmd_idx]
            if current_time >= cmd_time - 0.5 or generated_count >= request_count - len(planned_commands) + cmd_idx:
                # 插入预规划指令
                current_time = max(current_time, cmd_time)
                if current_time >= config.LATEST_REQUEST_TIME_S:
                    break

                time_str = f"{current_time:.1f}"
                person_id = next_id
                next_id += 1

                if cmd_type == 'update':
                    eid = cmd_data['elevator_id']
                    raw_line = f"[{time_str}]UPDATE-{eid}"
                    raw_lines.append(raw_line)
                    structured_requests.append({
                        'type': 'update',
                        'time': float(time_str),
                        'elevator_id': eid,
                        'raw': raw_line
                    })
                    updated_elevators.add(eid)
                    pending_recycle.add(eid)

                elif cmd_type == 'maint':
                    eid = cmd_data['elevator_id']
                    target_floor = cmd_data['target_floor']
                    raw_line = f"[{time_str}]MAINT-{eid}-{person_id}-{target_floor}"
                    raw_lines.append(raw_line)
                    structured_requests.append({
                        'type': 'maint',
                        'time': float(time_str),
                        'person_id': person_id,
                        'elevator_id': eid,
                        'target_floor': target_floor,
                        'raw': raw_line
                    })
                    maintained_elevators.add(eid)

                elif cmd_type == 'recycle':
                    backup_id = cmd_data['elevator_id']
                    main_id = cmd_data['main_id']
                    raw_line = f"[{time_str}]RECYCLE-{backup_id}"
                    raw_lines.append(raw_line)
                    structured_requests.append({
                        'type': 'recycle',
                        'time': float(time_str),
                        'elevator_id': backup_id,
                        'raw': raw_line
                    })
                    recycled_elevators.add(main_id)
                    pending_recycle.discard(main_id)

                cmd_idx += 1
                generated_count += 1
                # 时间步进
                current_time += round(random.uniform(0.1, 1.0), 1)
                continue

        # 生成普通乘客请求
        step_type = random.random()
        if step_type < 0.2:
            pass  # 20% 概率并发涌入 (时间戳不增加)
        elif step_type < 0.8:
            current_time += round(random.uniform(0.1, 2.0), 1)
        else:
            current_time += round(random.uniform(3.0, 5.0), 1)

        if current_time >= config.LATEST_REQUEST_TIME_S:
            break

        time_str = f"{current_time:.1f}"
        person_id = next_id
        next_id += 1

        _generate_passenger(raw_lines, structured_requests, time_str, person_id, current_time)
        generated_count += 1

    # ============ 确保所有 UPDATE 都有对应的 RECYCLE ============
    for eid in list(pending_recycle):
        backup_id = eid + config.BACKUP_ELEVATOR_OFFSET
        # 找一个合适的时间
        recycle_time = current_time + 1.0
        if eid in last_command_time:
            recycle_time = max(recycle_time, last_command_time[eid] + config.COMMAND_MIN_INTERVAL)

        if recycle_time >= config.LATEST_REQUEST_TIME_S:
            recycle_time = config.LATEST_REQUEST_TIME_S - 0.1

        time_str = f"{recycle_time:.1f}"
        raw_line = f"[{time_str}]RECYCLE-{backup_id}"
        raw_lines.append(raw_line)
        structured_requests.append({
            'type': 'recycle',
            'time': float(time_str),
            'elevator_id': backup_id,
            'raw': raw_line
        })
        pending_recycle.discard(eid)
        current_time = recycle_time

    return raw_lines, structured_requests


def _generate_passenger(raw_lines, structured_requests, time_str, person_id, current_time):
    """生成一条乘客请求 (HW7 格式: 同 HW6，不含 BY-电梯ID)"""
    from_floor = random.choice(config.VALID_FLOORS)
    to_floor = random.choice(config.VALID_FLOORS)
    while to_floor == from_floor:
        to_floor = random.choice(config.VALID_FLOORS)

    weight = random.randint(config.PASSENGER_WEIGHT_MIN, config.PASSENGER_WEIGHT_MAX)

    raw_line = f"[{time_str}]{person_id}-WEI-{weight}-FROM-{from_floor}-TO-{to_floor}"
    raw_lines.append(raw_line)

    structured_requests.append({
        'type': 'passenger',
        'time': float(time_str),
        'person_id': person_id,
        'from_floor': from_floor,
        'to_floor': to_floor,
        'weight': weight,
        'raw': raw_line
    })
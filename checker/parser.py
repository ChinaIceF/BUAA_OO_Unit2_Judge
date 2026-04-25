import re

# 预编译正则表达式以提高执行效率
# 1. 提取时间戳和后续内容的通用模式
# 匹配诸如 "[   1.4080]IN-98-B1-3" 的行
BASE_PATTERN = re.compile(r'^\[\s*(?P<time>\d+\.\d+)\s*\](?P<content>.*)$')

# 2. 提取各类动作具体参数的模式
ACTION_PATTERNS = {
    'RECEIVE': re.compile(r'^RECEIVE-(?P<person_id>\d+)-(?P<elevator_id>\d+)$'),
    'ARRIVE': re.compile(r'^ARRIVE-(?P<floor>[BF]\d)-(?P<elevator_id>\d+)$'),
    'OPEN': re.compile(r'^OPEN-(?P<floor>[BF]\d)-(?P<elevator_id>\d+)$'),
    'CLOSE': re.compile(r'^CLOSE-(?P<floor>[BF]\d)-(?P<elevator_id>\d+)$'),
    'IN': re.compile(r'^IN-(?P<person_id>\d+)-(?P<floor>[BF]\d)-(?P<elevator_id>\d+)$'),
    # 兼容 OUT-S (目标层下车) 和 OUT-F (中途下车)
    'OUT': re.compile(r'^OUT-(?P<status>[SF])-(?P<person_id>\d+)-(?P<floor>[BF]\d)-(?P<elevator_id>\d+)$'),
    # ============ HW6: 临时检修相关输出 ============
    # MAINT-ACCEPT-电梯ID-检修工人ID-验收目标楼层 (官方包自动输出)
    'MAINT_ACCEPT': re.compile(r'^MAINT-ACCEPT-(?P<elevator_id>\d+)-(?P<worker_id>\d+)-(?P<target_floor>[BF]\d)$'),
    # MAINT1-BEGIN-电梯ID (部件检修开始)
    'MAINT1_BEGIN': re.compile(r'^MAINT1-BEGIN-(?P<elevator_id>\d+)$'),
    # MAINT2-BEGIN-电梯ID (验收测试开始)
    'MAINT2_BEGIN': re.compile(r'^MAINT2-BEGIN-(?P<elevator_id>\d+)$'),
    # MAINT-END-电梯ID (验收测试结束)
    'MAINT_END': re.compile(r'^MAINT-END-(?P<elevator_id>\d+)$'),
    # ============ HW7 新增: 双轿厢改造与回收相关输出 ============
    # UPDATE-ACCEPT-主轿厢电梯ID (官方包自动输出)
    'UPDATE_ACCEPT': re.compile(r'^UPDATE-ACCEPT-(?P<elevator_id>\d+)$'),
    # UPDATE-BEGIN-主轿厢电梯ID (改造开始)
    'UPDATE_BEGIN': re.compile(r'^UPDATE-BEGIN-(?P<elevator_id>\d+)$'),
    # UPDATE-END-主轿厢电梯ID (改造结束)
    'UPDATE_END': re.compile(r'^UPDATE-END-(?P<elevator_id>\d+)$'),
    # RECYCLE-ACCEPT-备用轿厢电梯ID (官方包自动输出)
    'RECYCLE_ACCEPT': re.compile(r'^RECYCLE-ACCEPT-(?P<elevator_id>\d+)$'),
    # RECYCLE-BEGIN-备用轿厢电梯ID (回收开始)
    'RECYCLE_BEGIN': re.compile(r'^RECYCLE-BEGIN-(?P<elevator_id>\d+)$'),
    # RECYCLE-END-备用轿厢电梯ID (回收结束)
    'RECYCLE_END': re.compile(r'^RECYCLE-END-(?P<elevator_id>\d+)$'),
}

# 动作前缀到 key 的映射（处理 MAINT-/UPDATE-/RECYCLE- 开头的多种情况）
# 注意：长前缀必须在短前缀之前，避免 "UPDATE-BEGIN" 被 "UPDATE" 前缀截断
ACTION_PREFIX_ORDER = [
    ('MAINT-ACCEPT', 'MAINT_ACCEPT'),
    ('MAINT1-BEGIN', 'MAINT1_BEGIN'),
    ('MAINT2-BEGIN', 'MAINT2_BEGIN'),
    ('MAINT-END', 'MAINT_END'),
    ('UPDATE-ACCEPT', 'UPDATE_ACCEPT'),
    ('UPDATE-BEGIN', 'UPDATE_BEGIN'),
    ('UPDATE-END', 'UPDATE_END'),
    ('RECYCLE-ACCEPT', 'RECYCLE_ACCEPT'),
    ('RECYCLE-BEGIN', 'RECYCLE_BEGIN'),
    ('RECYCLE-END', 'RECYCLE_END'),
    ('RECEIVE', 'RECEIVE'),
    ('ARRIVE', 'ARRIVE'),
    ('OPEN', 'OPEN'),
    ('CLOSE', 'CLOSE'),
    ('IN', 'IN'),
    ('OUT', 'OUT'),
]


def parse_line(line: str) -> dict:
    """
    将单行输出解析为结构化字典
    :param line: Java 程序的标准输出行，例如 "[   1.4080]IN-98-B1-3"
    :return: 包含 time, action, 以及各个参数的字典
    """
    line = line.strip()
    if not line:
        return None

    # 1. 切割时间戳和内容实体
    base_match = BASE_PATTERN.match(line)
    if not base_match:
        raise ValueError(f"解析失败 (时间戳缺失或格式异常): {line}")

    timestamp = float(base_match.group('time'))
    content = base_match.group('content')

    # 2. 匹配具体动作并提取参数（按前缀优先级匹配）
    for prefix, action_key in ACTION_PREFIX_ORDER:
        if content.startswith(prefix):
            pattern = ACTION_PATTERNS[action_key]
            match = pattern.match(content)
            if match:
                result = {
                    'time': timestamp,
                    'action': action_key,
                    'raw': line
                }

                # 将正则捕获的命名组装入字典，并对数字进行类型转换
                match_dict = match.groupdict()
                for key, value in match_dict.items():
                    if key in ('person_id', 'elevator_id', 'worker_id'):
                        result[key] = int(value)
                    else:
                        result[key] = value

                return result

    raise ValueError(f"未知的动作指令或参数格式错误: {line}")


# ==========================================
# 简单的模块内测试 (供调试使用)
# ==========================================
if __name__ == '__main__':
    test_lines = [
        "[   1.0010]RECEIVE-98-3",
        "[   1.4080]OPEN-B1-3",
        "[   1.4080]IN-98-B1-3",
        "[   3.0300]OUT-S-98-F3-3",
        "[   2.6200]OUT-F-98-F1-1",
        # HW6 新增
        "[   1.0030]MAINT-ACCEPT-2-100-F2",
        "[   1.4090]MAINT1-BEGIN-2",
        "[   2.4130]MAINT2-BEGIN-2",
        "[   3.2270]MAINT-END-2",
        # HW7 新增
        "[   1.0010]UPDATE-ACCEPT-1",
        "[   1.8140]UPDATE-BEGIN-1",
        "[   2.8180]UPDATE-END-1",
        "[  19.9940]RECYCLE-ACCEPT-7",
        "[  19.9960]RECYCLE-BEGIN-7",
        "[  21.0000]RECYCLE-END-7",
    ]
    for tl in test_lines:
        print(parse_line(tl))
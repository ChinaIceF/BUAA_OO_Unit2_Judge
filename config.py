"""
全局配置模块
存放电梯系统的所有物理约束、楼层映射与生成边界，以及评测机运行参数
适配第七次作业（HW7）：新增双轿厢改造与回收相关参数
"""
import os

# ================= 楼层映射约束 =================
VALID_FLOORS = [
    "B4", "B3", "B2", "B1", 
    "F1", "F2", "F3", "F4", "F5", "F6", "F7"
]
FLOOR_TO_INDEX = {floor: idx for idx, floor in enumerate(VALID_FLOORS)}
INDEX_TO_FLOOR = {idx: floor for idx, floor in enumerate(VALID_FLOORS)}

# ================= 电梯物理约束 =================
ELEVATOR_NUM = 6
MAX_WEIGHT_LIMIT = 400
MOVE_TIME_MIN = 0.4
DOOR_OPEN_CLOSE_MIN = 0.4

# ================= 临时检修约束 (HW6) =================
MAINT_TEST_SPEED = 0.2              # 验收测试阶段移动速度 (s/层)
MAINT_REPAIR_MIN_WAIT = 1.0         # 部件检修最少等待时间 (s)
MAINT_MAX_RESPONSE_TIME = 7.0       # 检修响应时间上限 (MAINT-ACCEPT 到 MAINT-END)
MAINT_TARGET_FLOORS = ["B2", "B1", "F2", "F3"]  # 验收目标楼层集合

# ================= 双轿厢约束 (HW7 新增) =================
BACKUP_ELEVATOR_OFFSET = 6          # 备用轿厢 ID = 主轿厢 ID + 6
BACKUP_ELEVATOR_NUM = 6             # 备用轿厢数量 (ID 7-12)
TRANSFER_FLOOR = "F2"               # 换乘层
# 双轿厢模式下主轿厢可达楼层
MAIN_CAR_FLOORS_DOUBLE = ["F2", "F3", "F4", "F5", "F6", "F7"]
# 备用轿厢可达楼层
BACKUP_CAR_FLOORS = ["B4", "B3", "B2", "B1", "F1", "F2"]
UPDATE_STOP_TIME = 1.0              # 双轿厢改造最少等待时间 (s)
UPDATE_MAX_RESPONSE_TIME = 6.0      # 改造响应时间上限 (UPDATE-ACCEPT 到 UPDATE-END)
RECYCLE_STOP_TIME = 1.0             # 双轿厢回收最少等待时间 (s)
RECYCLE_MAX_RESPONSE_TIME = 6.0     # 回收响应时间上限 (RECYCLE-ACCEPT 到 RECYCLE-END)
UPDATE_STAGING_FLOOR = "F3"         # 改造时主轿厢需到达的楼层
COMMAND_MIN_INTERVAL = 8.0          # 同一电梯MAINT/UPDATE/RECYCLE指令最小间隔 (s)

# ================= 数据生成约束 (适配 HW7 互测标准) =================
PASSENGER_WEIGHT_MIN = 50
PASSENGER_WEIGHT_MAX = 100
MAX_REQUEST_COUNT = 70           # 互测数据限制：指令数不超过 70 (包括乘客、检修、改造、回收)
MIN_REQUEST_COUNT = 1
LATEST_REQUEST_TIME_S = 50

# 浮点数比较容差
EPSILON = 1e-4

# 程序最大运行时间（互测标准 T_max = 180s）
PROGRAM_TIMEOUT_S = 180

# ================= 评测机多进程与路径配置 =================
# 核心并发数：决定同时跑几个 TestBatch (注意：设置过大容易导致 CPU 满载引起线程假死超时)
POOL_SIZE = 16

# 路径配置
BASE_DIR = os.path.dirname("./")
JAR_DIR = os.path.join(BASE_DIR, "jar")
LOG_DIR = os.path.join(BASE_DIR, "log")

# 确保目录存在
os.makedirs(JAR_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)
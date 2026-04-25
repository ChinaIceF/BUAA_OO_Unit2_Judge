# BUAA_OO_Unit2_Judge
An automatic judge for Unit 2 of the BUAA OO course, assisted by Claude Opus 4.6

## 快速开始

### 环境要求
- Python 3.8+（无需安装第三方库）
- Java Runtime Environment（用于运行被测 jar 包）

### 使用方法

**1. 放置被测程序**

将待测试的 `.jar` 文件放入 `jar/` 目录。没有该目录请手动创建。

**2. 自动化压测（随机数据）**

```bash
python -X utf8 main.py
```

自动生成随机测试数据，持续对所有 jar 进行批量测试。发现 bug 时会保留现场。按 `Ctrl+C` 停止。

**3. 手动测试（指定数据）**

```bash
python -X utf8 manual_test.py
```

读取项目根目录下的 `testcase.txt` 作为输入，逐一测试所有 jar。测试完成后打印每个 jar 的正确性、运行时间和错误原因。

**4. 导出测试数据**

```bash
python export.py
```

交互式生成随机测试数据并导出为文件。

---

## 项目结构

```
.
├── main.py                    # 入口：自动化批量压测
├── manual_test.py             # 入口：手动指定输入测试
├── export.py                  # 工具：导出随机测试数据
├── config.py                  # 全局配置：物理约束、时间常量、路径
│
├── generator/
│   └── data_builder.py        # 随机测试数据生成器
│
├── runner/
│   ├── java_runner.py         # Java 进程管理：投喂、超时、kill
│   └── batch_worker.py        # 批次调度：并发运行 + 结果收集
│
├── checker/
│   ├── parser.py              # 输出解析器：正则提取结构化数据
│   ├── elevator_state.py      # 电梯状态机：物理约束 + 状态转移
│   ├── passenger_state.py     # 乘客状态机：生命周期追踪
│   └── rule_validator.py      # 裁判主控：串联所有校验逻辑
│
├── jar/                       # 存放被测 jar 包
├── log/                       # 测试日志与错误现场
├── utils/                     # 工具文件
└── testcase.txt               # 手动测试输入（manual_test.py 使用）
```

---

## 架构详解

本评测机采用**影子状态机**（Shadow State Machine）架构：为每部电梯和每位乘客维护一份独立的状态副本，逐行消费 Java 程序的输出，同步推演状态变化。任何一步推演中发现违反物理规则或业务约束，立即报错。

核心数据流：

```
testcase.txt / 随机生成
        │
        ▼
┌──────────────────┐
│  java_runner.py  │ ── 按时间戳投喂 stdin，异步收集 stdout
└──────────────────┘
        │ output_lines
        ▼
┌──────────────────┐      ┌────────────────────┐
│  rule_validator  │ ───▶ │  parser.py         │  逐行正则提取
│     .py          │      └────────────────────┘
│                  │      ┌────────────────────┐
│  (裁判主控)      │ ───▶ │  elevator_state.py │  电梯状态推演
│                  │      └────────────────────┘
│                  │      ┌────────────────────┐
│                  │ ───▶ │  passenger_state.py │  乘客状态推演
└──────────────────┘      └────────────────────┘
```

---

## 各模块详细说明

### `config.py` — 全局配置

集中管理所有物理常量和运行参数，方便迁移到新作业时只改这一个文件。

| 配置项 | 说明 | 示例值 |
|--------|------|--------|
| `VALID_FLOORS` | 合法楼层列表 | `["B4"..."F7"]` |
| `FLOOR_TO_INDEX` | 楼层→数字索引映射 | 用于判断相邻楼层 |
| `ELEVATOR_NUM` | 主轿厢数量 | `6` |
| `MAX_WEIGHT_LIMIT` | 额定载重 | `400` |
| `MOVE_TIME_MIN` | 每层最短移动时间 | `0.4s` |
| `DOOR_OPEN_CLOSE_MIN` | 开关门最短时间 | `0.4s` |
| `MAINT_*` | 检修相关约束 | 速度、等待时间、响应上限 |
| `UPDATE_*/RECYCLE_*` | 双轿厢相关约束 | 改造/回收等待时间、响应上限 |
| `PROGRAM_TIMEOUT_S` | 程序最大运行时间 | `180s` |
| `POOL_SIZE` | 压测并发进程数 | `16` |

**迁移提示**：新作业若修改楼层范围、电梯数量、移动速度等，只需修改此文件。

---

### `generator/data_builder.py` — 测试数据生成器

负责生成符合指导书输入格式的随机合法测试数据。

**生成策略系统**

评测机随机选择以下策略之一来生成数据，覆盖不同的测试场景：

| 策略 | 行为 |
|------|------|
| `normal` | 均衡：少量改造 + 少量检修 + 正常乘客 |
| `heavy_update` | 极端：3-6 部电梯集中改造 |
| `heavy_maint` | 极端：3-6 部电梯集中检修 |
| `mixed_all` | 混合：改造 + 检修同时出现 |
| `pure_passenger` | 纯乘客请求，无特殊指令 |
| `rapid_ur` | 快速改造+回收，压缩时间间隔 |

**关键约束保证**

- 同一电梯的 MAINT/UPDATE/RECYCLE 指令间隔 ≥ 8s
- 每个 UPDATE 必有配对的 RECYCLE（保证系统结束时所有备用轿厢被回收）
- 乘客起终点不同、体重在合法范围内
- 指令总数不超过互测上限

**迁移提示**：新作业若新增输入指令类型，在此文件添加生成逻辑，并在策略中分配概率。

---

### `runner/java_runner.py` — Java 进程管理

负责启动 Java 进程、按时间戳投喂输入、收集输出，并实现超时保护。

**核心机制**

1. **定时投喂**：解析输入行的时间戳 `[T]`，用 `time.sleep()` 等待到对应的实际时间后写入 stdin
2. **异步读取**：使用独立的 daemon 线程持续读取 stdout/stderr，避免 pipe buffer 满导致死锁
3. **超时保护**：
   - 投喂阶段：每次投喂前检查累计时间
   - 等待阶段：`process.wait(timeout=remaining)`
   - 强制终止：Windows 使用 `taskkill /F /T /PID` 杀掉整棵进程树

**迁移提示**：此文件通常无需修改。若被测程序不是 jar 包（如 Python/C++），修改 `subprocess.Popen` 的启动命令即可。

---

### `runner/batch_worker.py` — 批次调度器

一个 batch = 一组随机数据 × 所有 jar。每个 batch 内部用 `ThreadPoolExecutor` 并发运行所有 jar，然后逐一校验输出。

**输出结构**

失败时自动保存到 `log/` 目录：
```
Batch_XXXX_Failed/
├── input.txt                # 本次输入数据
├── xxx.jar_output.txt       # 每个 jar 的原始输出
└── summary.txt              # 错误总结报告
```

**迁移提示**：此文件通常无需修改。

---

### `checker/parser.py` — 输出解析器

用正则表达式将 Java 程序的每行输出解析为结构化字典。

**解析流程**

```
"[   1.4080]IN-98-B1-3"
         │
         ▼
1. BASE_PATTERN 提取时间戳 1.408 和内容 "IN-98-B1-3"
2. ACTION_PREFIX_ORDER 按前缀优先级匹配到 "IN"
3. ACTION_PATTERNS["IN"] 正则提取 person_id=98, floor=B1, elevator_id=3
         │
         ▼
{'time': 1.408, 'action': 'IN', 'person_id': 98, 'floor': 'B1', 'elevator_id': 3}
```

**前缀优先级**

`ACTION_PREFIX_ORDER` 中长前缀必须排在短前缀之前。例如 `UPDATE-ACCEPT` 必须在 `UPDATE-BEGIN` 前面，都必须在通用的 `ARRIVE` 等短前缀前面。否则 `UPDATE-ACCEPT-1` 可能被 `ARRIVE` 等前缀误匹配。

**迁移提示**：新作业若新增输出格式，在 `ACTION_PATTERNS` 添加正则，并在 `ACTION_PREFIX_ORDER` 中插入正确的位置。

---

### `checker/elevator_state.py` — 电梯状态机

每部电梯一个实例，追踪物理状态和业务状态。这是评测机最核心的模块。

**状态转移图**

```
NORMAL ──MAINT-ACCEPT──→ REP_ACCEPT ──MAINT1-BEGIN──→ REPAIR ──MAINT2-BEGIN──→ TEST ──MAINT-END──→ NORMAL
NORMAL ──UPDATE-ACCEPT─→ UP_ACCEPT  ──UPDATE-BEGIN──→ UPDATE ──UPDATE-END──→  DOUBLE
DOUBLE ──RECYCLE-ACCEPT→ REC_ACCEPT ──RECYCLE-BEGIN→  RECYCLE ──RECYCLE-END─→ NORMAL
```

**校验维度**

| 维度 | 校验内容 |
|------|---------|
| 物理移动 | 只能移动到相邻楼层、移动时间 ≥ 最小值、移动时必须关门 |
| 楼层范围 | 双轿厢模式下主轿厢 F2-F7，备用轿厢 B4-F2 |
| 开关门 | 不能重复开/关、开到关间隔 ≥ 0.4s |
| 载重 | 关门时总重量 ≤ 额定载重 |
| RECEIVE | 有未完成 RECEIVE 或收到特殊指令才能移动 |
| 换乘层豁免 | DOUBLE/REC_ACCEPT/RECYCLE 状态下可从 F2 无 RECEIVE 移动一层 |
| 状态转移 | 各状态的前置条件（楼层、关门、无乘客、RECEIVE 已结束等） |
| 时间约束 | 检修/改造/回收的等待时间和响应时间上限 |

**迁移提示**：新作业若修改状态转移规则或新增状态，在此文件添加对应的 `handle_xxx` 方法，并更新 `_is_move_allowed_without_receive` 中的豁免条件。

---

### `checker/passenger_state.py` — 乘客状态机

追踪每位乘客的完整生命周期：

```
UNRECEIVED ──RECEIVE──→ WAITING ──IN──→ INSIDE ──OUT-S──→ DELIVERED
                                           │
                                           └──OUT-F──→ UNRECEIVED (中途下车，可重新 RECEIVE)
```

**校验内容**
- 不能重复 RECEIVE、不能 RECEIVE 已到达的乘客
- 只能进入当前 RECEIVE 的电梯
- IN 时楼层必须与乘客当前位置一致
- OUT-S 时楼层必须是目标楼层
- 检修工人有独立的进出逻辑（不需要 RECEIVE）

**迁移提示**：此文件通常变动较小。若新作业修改乘客行为规则（如不允许中途下车），修改 `handle_out` 即可。

---

### `checker/rule_validator.py` — 裁判主控

串联所有校验组件，是评测机的"大脑"。

**初始化**
- 创建 12 部电梯的状态实例（6 主 + 6 备用，备用初始在暗室中）
- 建立同井配对关系（电梯 i ↔ 电梯 i+6）
- 从输入数据初始化乘客和检修工人的影子副本

**逐行校验流程**
1. 全局时间倒流校验（时间戳必须非递减）
2. 按 action 类型路由到对应处理分支
3. 同步更新电梯和乘客双方的状态
4. 双轿厢碰撞检测（ARRIVE 后检查同井另一轿厢位置）

**终局检查**
- 所有乘客必须已到达目标楼层
- 所有检修工人必须已完成
- 所有电梯必须关门、无乘客、状态为 NORMAL 或 DOUBLE

**迁移提示**：新作业新增的输出动作类型在 `validate_output` 的路由分支中添加处理逻辑。终局检查条件也可能需要调整。

---

### `main.py` — 自动化压测入口

使用 `multiprocessing.Pool` 持续运行 batch，`imap_unordered` 异步获取结果，实时打印进度。发现 bug 时不停止，而是记录现场并继续压测。

### `manual_test.py` — 手动测试入口

读取 `testcase.txt`，解析为结构化数据，对所有 jar 并发测试，实时显示计时，最后打印每个 jar 的正确性、运行时间和错误原因。失败时保存到 `log/YYYYMMDD_HHMMSS_Manual/`。

---

## 迁移指南：适配新作业

以下是将评测机迁移到新作业的推荐步骤：

### 1. 更新配置（`config.py`）
- 修改楼层范围、电梯数量、移动速度等物理常量
- 添加新作业特有的时间约束

### 2. 更新解析器（`checker/parser.py`）
- 在 `ACTION_PATTERNS` 中添加新输出格式的正则
- 在 `ACTION_PREFIX_ORDER` 中按长度递减插入新前缀

### 3. 扩展状态机（`checker/elevator_state.py`）
- 添加新状态常量
- 实现 `handle_xxx` 方法
- 更新 `_is_move_allowed_without_receive` 中的豁免逻辑

### 4. 更新裁判（`checker/rule_validator.py`）
- 在 `validate_output` 中添加新 action 的路由分支
- 更新 `_final_check` 中的终局条件

### 5. 更新生成器（`generator/data_builder.py`）
- 添加新指令类型的生成逻辑
- 设计覆盖新场景的极端策略

### 6. 验证
- 用指导书样例测试 parser + validator
- 运行压测确认无误报

---

## 错误报告格式

自动压测和手动测试产生的错误报告保存在 `log/` 目录：

```
log/
├── 20260420_122647_Hack/          # 自动压测
│   └── Batch_0017_Failed/
│       ├── input.txt              # 触发 bug 的输入
│       ├── xxx.jar_output.txt     # 被测程序原始输出
│       └── summary.txt            # 错误摘要
│
└── 20260422_083000_Manual/        # 手动测试
    ├── input.txt
    ├── xxx.jar_output.txt
    └── summary.txt
```

## License

MIT

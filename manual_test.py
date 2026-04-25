"""
手动测试模式：读取 testcase.txt 作为输入，对所有 jar 做测试
实时显示评测时间，完成后打印每个 jar 的正确性、错误原因和运行时间
"""
import os
import sys
import re
import glob
import time
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

import config
from runner.java_runner import run_java_program
from checker.rule_validator import RuleValidator


# ==========================================
# 输入解析器：将 testcase.txt 解析为结构化数据
# ==========================================
INPUT_PATTERNS = {
    'passenger': re.compile(
        r'^\[\s*(?P<time>\d+\.\d+)\s*\]'
        r'(?P<person_id>\d+)-WEI-(?P<weight>\d+)-FROM-(?P<from>[BF]\d)-TO-(?P<to>[BF]\d)$'
    ),
    'maint': re.compile(
        r'^\[\s*(?P<time>\d+\.\d+)\s*\]'
        r'MAINT-(?P<elevator_id>\d+)-(?P<worker_id>\d+)-(?P<target_floor>[BF]\d)$'
    ),
    'update': re.compile(
        r'^\[\s*(?P<time>\d+\.\d+)\s*\]'
        r'UPDATE-(?P<elevator_id>\d+)$'
    ),
    'recycle': re.compile(
        r'^\[\s*(?P<time>\d+\.\d+)\s*\]'
        r'RECYCLE-(?P<elevator_id>\d+)$'
    ),
}


def parse_input_file(filepath: str) -> tuple:
    """
    解析 testcase.txt 为 (raw_lines, structured_requests)
    """
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    raw_lines = []
    structured_requests = []

    for line in content.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        raw_lines.append(line)

        # 尝试匹配各种输入格式
        m = INPUT_PATTERNS['passenger'].match(line)
        if m:
            structured_requests.append({
                'type': 'passenger',
                'time': float(m.group('time')),
                'person_id': int(m.group('person_id')),
                'from_floor': m.group('from'),
                'to_floor': m.group('to'),
                'weight': int(m.group('weight')),
                'raw': line
            })
            continue

        m = INPUT_PATTERNS['maint'].match(line)
        if m:
            structured_requests.append({
                'type': 'maint',
                'time': float(m.group('time')),
                'person_id': int(m.group('worker_id')),
                'elevator_id': int(m.group('elevator_id')),
                'target_floor': m.group('target_floor'),
                'raw': line
            })
            continue

        m = INPUT_PATTERNS['update'].match(line)
        if m:
            structured_requests.append({
                'type': 'update',
                'time': float(m.group('time')),
                'elevator_id': int(m.group('elevator_id')),
                'raw': line
            })
            continue

        m = INPUT_PATTERNS['recycle'].match(line)
        if m:
            structured_requests.append({
                'type': 'recycle',
                'time': float(m.group('time')),
                'elevator_id': int(m.group('elevator_id')),
                'raw': line
            })
            continue

        print(f"  [警告] 无法解析的输入行，已跳过: {line}")

    return raw_lines, structured_requests


# ==========================================
# 实时计时器（独立线程）
# ==========================================
class LiveTimer:
    def __init__(self):
        self.start_time = None
        self._stop_event = threading.Event()
        self._thread = None

    def start(self):
        self.start_time = time.time()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._tick, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _tick(self):
        while not self._stop_event.is_set():
            elapsed = time.time() - self.start_time
            print(f"\r  ⏱ 评测进行中... 已用时 {elapsed:.1f}s   ", end="", flush=True)
            self._stop_event.wait(timeout=0.5)


# ==========================================
# 主逻辑
# ==========================================
def main():
    print("=" * 60)
    print("🔧 手动测试模式")
    print("=" * 60)

    # 1. 读取 testcase.txt
    testcase_path = os.path.join(config.BASE_DIR, "testcase.txt")
    if not os.path.exists(testcase_path):
        print(f"❌ 错误：找不到 {testcase_path}！请在项目根目录放置 testcase.txt")
        sys.exit(1)

    raw_lines, structured_requests = parse_input_file(testcase_path)
    print(f"📄 已加载 testcase.txt：共 {len(raw_lines)} 条指令")

    # 2. 扫描 jar 包
    jar_paths = glob.glob(os.path.join(config.JAR_DIR, "*.jar"))
    if not jar_paths:
        print(f"❌ 错误：在 {config.JAR_DIR} 目录下找不到任何 .jar 文件！")
        sys.exit(1)

    print(f"📦 发现 {len(jar_paths)} 个待测目标:")
    for path in jar_paths:
        print(f"   - {os.path.basename(path)}")
    print("-" * 60)

    # 3. 并发运行所有 jar
    results = {}
    timer = LiveTimer()
    timer.start()

    with ThreadPoolExecutor(max_workers=len(jar_paths)) as executor:
        future_to_jar = {
            executor.submit(_run_and_measure, jar_path, raw_lines): jar_path
            for jar_path in jar_paths
        }

        for future in as_completed(future_to_jar):
            jar_path = future_to_jar[future]
            jar_name = os.path.basename(jar_path)
            results[jar_name] = future.result()

    timer.stop()
    total_time = time.time() - timer.start_time
    print(f"\r  ⏱ 评测完成！总耗时 {total_time:.1f}s          ")
    print("=" * 60)

    # 4. 校验输出
    any_failed = False
    for jar_name, res in results.items():
        if res["error"]:
            res["failed"] = True
            any_failed = True
            continue
        try:
            validator = RuleValidator(structured_requests)
            validator.validate_output(res["output"])
            res["failed"] = False
            res["error"] = None
        except Exception as e:
            res["failed"] = True
            res["error"] = str(e)
            any_failed = True

    # 5. 打印结果
    print("\n📊 评测结果汇总:")
    print("-" * 60)
    for jar_name, res in results.items():
        status = "❌ 失败" if res["failed"] else "✅ 通过"
        runtime = f"{res['runtime']:.2f}s" if res['runtime'] is not None else "N/A"
        print(f"\n  🎯 {jar_name}")
        print(f"     状态: {status}")
        print(f"     运行时间: {runtime}")
        if res["failed"] and res["error"]:
            # 截断过长的错误信息
            error_msg = res["error"]
            if len(error_msg) > 500:
                error_msg = error_msg[:500] + "..."
            print(f"     错误原因: {error_msg}")
    print("\n" + "=" * 60)

    # 6. 如果有失败，保存错误报告
    if any_failed:
        run_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        failed_dir = os.path.join(config.LOG_DIR, f"{run_timestamp}_Manual")
        os.makedirs(failed_dir, exist_ok=True)

        # 保存输入
        with open(os.path.join(failed_dir, "input.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(raw_lines))

        # 保存每个 jar 的输出
        for jar_name, res in results.items():
            if res["output"]:
                with open(os.path.join(failed_dir, f"{jar_name}_output.txt"), "w", encoding="utf-8") as f:
                    f.write("\n".join(res["output"]))

        # 保存错误总结
        with open(os.path.join(failed_dir, "summary.txt"), "w", encoding="utf-8") as f:
            f.write(f"=== 手动测试错误总结报告 ===\n\n")
            for jar_name, res in results.items():
                if res["failed"]:
                    f.write(f"❌ 嫌疑人: {jar_name}\n")
                    f.write(f"📝 错误原因:\n{res['error']}\n")
                    f.write("-" * 50 + "\n")

        print(f"📂 错误报告已保存至: {failed_dir}")
    else:
        print("🎉 全员通过！无需保存错误报告。")


def _run_and_measure(jar_path: str, raw_lines: list) -> dict:
    """运行单个 jar 并测量运行时间"""
    start = time.time()
    try:
        output_lines = run_java_program(jar_path, raw_lines)
        runtime = time.time() - start
        return {"output": output_lines, "error": None, "failed": False, "runtime": runtime}
    except Exception as e:
        runtime = time.time() - start
        return {"output": [], "error": str(e), "failed": True, "runtime": runtime}


if __name__ == "__main__":
    main()

# ==========================================
# 正在重构模块: main.py
# ==========================================
import os
import sys
import glob
from datetime import datetime
import multiprocessing

import config
from runner.batch_worker import run_test_batch


def main():
    print("=" * 60)
    print("🚀 OO 多线程电梯互测杀戮机器 (v2.0 动态进度版) 启动")
    print("=" * 60)

    jar_paths = glob.glob(os.path.join(config.JAR_DIR, "*.jar"))
    if not jar_paths:
        print(f"❌ 错误：在 {config.JAR_DIR} 目录下找不到任何 .jar 文件！")
        sys.exit(1)

    print(f"📦 发现 {len(jar_paths)} 个待测目标:")
    for path in jar_paths:
        print(f"   - {os.path.basename(path)}")

    run_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_base_dir = os.path.join(config.LOG_DIR, f"{run_timestamp}_Hack")
    os.makedirs(log_base_dir, exist_ok=True)

    print(f"\n📂 本次行动代号: {run_timestamp}_Hack")
    print(f"🔥 并发引擎已预热完毕，最大进程池容量: {config.POOL_SIZE}")
    print("\n按 [Ctrl + C] 可随时强行终止测试。\n")
    print("-" * 60)

    pool = multiprocessing.Pool(processes=config.POOL_SIZE)
    completed_batches = 0
    total_batches = 100000

    try:
        # 将参数打包为元组传入生成器
        task_generator = ((i, jar_paths, log_base_dir) for i in range(1, total_batches + 1))

        # imap_unordered 会异步产出完成的任务结果
        for batch_id, is_passed, failed_dir in pool.imap_unordered(run_test_batch, task_generator):
            completed_batches += 1

            if is_passed:
                # \r 回到行首，end="" 不换行，flush=True 强制立即输出到屏幕
                print(
                    f"\r⚡ 压测中... | 总计已运行: {completed_batches} 个 Batch | 最近完成: Batch {batch_id:04d} ✅ 全员生还   ",
                    end="", flush=True)
            else:
                # 抓到 BUG 时使用 \n 换行，把错误信息永久留在屏幕上，防止被覆盖
                print(f"\n\n💥 [总计已运行: {completed_batches} 个] 抓到 BUG！")
                print(f"❌ 案发现场 Batch {batch_id:04d} 已封锁至: {failed_dir}")
                print("-" * 60)
                # 重新打印一次占位，让接下来的 \r 继续正常工作
                print(f"\r⚡ 压测中... | 总计已运行: {completed_batches} 个 Batch | 等待下一个结果...   ", end="",
                      flush=True)

    except KeyboardInterrupt:
        print("\n\n🛑 收到中止指令！正在强行关闭所有测试进程...")
        pool.terminate()
        pool.join()
        print(f"🏁 测试已终止。日志存档目录：\n{log_base_dir}")
        sys.exit(0)

    except Exception as e:
        print(f"\n❌ 引擎崩溃：{e}")
        pool.terminate()
        pool.join()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
import subprocess
import time
import re
import threading
import os
import signal

import config


def run_java_program(jar_path: str, raw_lines: list) -> list:
    """
    运行 Java 程序并进行准时的数据投喂 (静默模式，含超时检测)
    :param jar_path: Java 编译打包后的 .jar 文件路径
    :param raw_lines: 包含时间戳前缀的纯文本输入序列
    :return: 捕获到的标准输出(stdout)的按行列表
    :raises RuntimeError: 进程超时、非正常退出或产生错误日志
    """
    try:
        # 静默拉起 Java 进程
        process = subprocess.Popen(
            ['java', '-jar', jar_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
            # Windows 上使用 CREATE_NEW_PROCESS_GROUP 以便后续 kill 整棵进程树
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0
        )
    except FileNotFoundError:
        raise RuntimeError(f"无法启动进程！请检查路径：{jar_path}")

    # 【关键修复】使用独立线程异步收集 stdout，防止 pipe buffer 满导致死锁
    stdout_lines = []
    stderr_chunks = []
    timed_out = False

    def _drain_stdout():
        """持续读取 stdout 直到 EOF"""
        try:
            for line in process.stdout:
                stripped = line.strip()
                if stripped:
                    stdout_lines.append(stripped)
        except Exception:
            pass

    def _drain_stderr():
        """持续读取 stderr 直到 EOF"""
        try:
            for line in process.stderr:
                stderr_chunks.append(line)
        except Exception:
            pass

    # 启动读取线程（daemon=True 确保主进程退出时线程自动终止）
    stdout_thread = threading.Thread(target=_drain_stdout, daemon=True)
    stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
    stdout_thread.start()
    stderr_thread.start()

    # 主线程负责按时投喂输入
    start_time = time.time()
    timeout_limit = config.PROGRAM_TIMEOUT_S
    time_pattern = re.compile(r'^\[\s*(?P<ts>\d+\.\d+)\s*\](?P<content>.*)$')

    for line in raw_lines:
        # 投喂阶段超时检测
        elapsed = time.time() - start_time
        if elapsed > timeout_limit:
            timed_out = True
            break

        match = time_pattern.match(line)
        if match:
            expected_time = float(match.group('ts'))
            # 提取纯正文内容投喂
            input_content = match.group('content').strip()

            elapsed_time = time.time() - start_time

            # 阻塞睡眠等待投喂时机（但不超过超时上限）
            if expected_time > elapsed_time:
                sleep_duration = expected_time - elapsed_time
                remaining = timeout_limit - (time.time() - start_time)
                if sleep_duration > remaining:
                    # 即将超时，sleep 到超时上限即可
                    time.sleep(max(0, remaining))
                    timed_out = True
                    break
                time.sleep(sleep_duration)

            try:
                process.stdin.write(input_content + '\n')
                process.stdin.flush()
            except BrokenPipeError:
                break

    # 投喂结束，发送 EOF
    try:
        process.stdin.close()
    except Exception:
        pass

    if not timed_out:
        # 等待进程结束，但设置超时保护
        remaining = timeout_limit - (time.time() - start_time)
        try:
            process.wait(timeout=max(0, remaining))
        except subprocess.TimeoutExpired:
            timed_out = True

    # 如果超时，强制终止进程
    if timed_out:
        _force_kill(process)
        total_elapsed = time.time() - start_time
        raise RuntimeError(
            f"[运行超时] 程序运行时间 {total_elapsed:.1f}s 超过上限 {timeout_limit}s，已被强制终止！")

    # 等待读取线程完成
    stdout_thread.join(timeout=10)
    stderr_thread.join(timeout=10)

    stderr_data = ''.join(stderr_chunks).strip()

    # 发现异常直接向外抛出，方便 batch_worker 捕获并生成错误报告
    if process.returncode != 0 or stderr_data:
        raise RuntimeError(f"进程非正常退出或产生错误日志 (退出码 {process.returncode}):\n{stderr_data}")

    return stdout_lines


def _force_kill(process):
    """强制终止进程及其子进程"""
    try:
        if os.name == 'nt':
            # Windows: 使用 taskkill /T 终止整棵进程树
            subprocess.run(
                ['taskkill', '/F', '/T', '/PID', str(process.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5
            )
        else:
            # Unix: 发送 SIGKILL 到进程组
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except Exception:
        # 最后兜底
        try:
            process.kill()
        except Exception:
            pass
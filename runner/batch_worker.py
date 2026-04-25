
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from generator.data_builder import generate_test_data
from runner.java_runner import run_java_program
from checker.rule_validator import RuleValidator


def run_test_batch(args: tuple) -> tuple:
    """
    运行一个完整的测试批次 (静默模式，只返回结果)
    :param args: (batch_id, jar_paths, log_base_dir)
    :return: (batch_id, is_passed, failed_dir)
    """
    batch_id, jar_paths, log_base_dir = args
    raw_lines, structured_requests = generate_test_data()
    results = {}

    with ThreadPoolExecutor(max_workers=len(jar_paths)) as executor:
        future_to_jar = {
            executor.submit(run_java_program, jar_path, raw_lines): jar_path
            for jar_path in jar_paths
        }

        for future in as_completed(future_to_jar):
            jar_path = future_to_jar[future]
            jar_name = os.path.basename(jar_path)
            try:
                output_lines = future.result()
                results[jar_name] = {"output": output_lines, "error": None, "failed": False}
            except Exception as e:
                results[jar_name] = {"output": [], "error": str(e), "failed": True}

    batch_failed = False

    for jar_name, res in results.items():
        if res["failed"]:
            batch_failed = True
            continue
        try:
            validator = RuleValidator(structured_requests)
            validator.validate_output(res["output"])
        except Exception as e:
            res["error"] = str(e)
            res["failed"] = True
            batch_failed = True

    if batch_failed:
        failed_dir = os.path.join(log_base_dir, f"Batch_{batch_id:04d}_Failed")
        os.makedirs(failed_dir, exist_ok=True)

        with open(os.path.join(failed_dir, "input.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(raw_lines))

        for jar_name, res in results.items():
            if res["output"]:
                with open(os.path.join(failed_dir, f"{jar_name}_output.txt"), "w", encoding="utf-8") as f:
                    f.write("\n".join(res["output"]))

        with open(os.path.join(failed_dir, "summary.txt"), "w", encoding="utf-8") as f:
            f.write(f"=== 批次 {batch_id} 错误总结报告 ===\n\n")
            for jar_name, res in results.items():
                if res["failed"]:
                    f.write(f"❌ 嫌疑人: {jar_name}\n")
                    f.write(f"📝 错误原因:\n{res['error']}\n")
                    f.write("-" * 50 + "\n")

        return (batch_id, False, failed_dir)

    return (batch_id, True, None)
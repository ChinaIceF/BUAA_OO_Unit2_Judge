import os
import time

from generator.data_builder import generate_test_data


if __name__ == "__main__":
    while True:
        raw_lines, structured_requests = generate_test_data()

        filepath = input("Path >>>")
        if filepath.strip() == "":
            filename = f"export_{time.asctime().replace(':', '-')}.txt"
            filepath = os.path.join("export_testcases", filename)

        with open(filepath, "w") as f:
            f.writelines(raw_lines)

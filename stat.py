#!/usr/bin/env python3
from pathlib import Path

# Thư mục chứa các file CSV
data_dir = Path("/data/ner_output")

# File kết quả thống kê
out_file = Path("record_stats.txt")

lines_out = []

for csv_path in sorted(data_dir.glob("*.csv")):
    # Đếm số dòng trong file
    with csv_path.open("r", encoding="utf-8") as f:
        total_lines = sum(1 for _ in f)

    # Nếu có header thì coi record = số dòng - 1
    num_records = max(total_lines - 1, 0)

    # Ghi theo dạng: <tên file>\t<số record>
    lines_out.append(f"{csv_path.name}\t{num_records}")

# Lưu ra file txt
with out_file.open("w", encoding="utf-8") as f:
    f.write("\n".join(lines_out))

print(f"Đã lưu thống kê vào: {out_file}")

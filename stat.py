#!/usr/bin/env python3
from pathlib import Path
import csv

# Thư mục chứa các file CSV
data_dir = Path("/data/ner_output")

# File kết quả thống kê
out_file = Path("record_stats.txt")

lines_out = []
sum_records = 0
for csv_path in sorted(data_dir.glob("*.csv")):

    # Đếm số RECORD thực sự bằng csv.reader
    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.reader(f)
        rows = sum(1 for _ in reader)

    # Trừ header nếu có
    num_records = max(rows - 1, 0)
    sum_records += num_records
    # Ghi theo dạng: <tên file> \t <num_records>
    lines_out.append(f"{csv_path.name}\t{num_records}")

# Thêm dòng tổng và lưu file thống kê
lines_out.append(f"TOTAL\t{sum_records}")

with out_file.open("w", encoding="utf-8") as f:
    f.write("\n".join(lines_out))
    f.write("\n")

print(f"Đã lưu thống kê vào: {out_file}")

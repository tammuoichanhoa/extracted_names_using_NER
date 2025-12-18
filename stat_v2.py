#!/usr/bin/env python3
from pathlib import Path
import csv
import sys

# Tăng giới hạn kích thước field CSV
csv.field_size_limit(sys.maxsize)

# Thư mục gốc chứa các thư mục con
root_dir = Path("/home/dev/ner")

# File kết quả thống kê
out_file = Path("record_stats_v2.txt")

lines_out = []

# Tìm tất cả file articles.csv
for csv_path in sorted(root_dir.rglob("articles.csv")):

    # Đếm số bản ghi (số row thực sự)
    with csv_path.open("r", encoding="utf-8", errors="ignore") as f:
        reader = csv.reader(f)
        rows = sum(1 for _ in reader)

    # Trừ header nếu có
    num_records = max(rows - 1, 0)

    lines_out.append(f"{csv_path}\t{num_records}")

# Ghi ra file kết quả
with out_file.open("w", encoding="utf-8") as f:
    f.write("\n".join(lines_out))

print(f"Đã lưu thống kê vào: {out_file}")

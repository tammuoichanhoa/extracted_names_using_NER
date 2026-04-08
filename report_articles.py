import csv
import sys
from pathlib import Path

ROOT = Path("/mnt/drive2/baoanh_crawler_text/")

# Tăng giới hạn kích thước field để tránh lỗi "field larger than field limit"
# Dùng sys.maxsize, nếu hệ thống không cho phép thì giảm dần
max_limit = sys.maxsize
while True:
    try:
        csv.field_size_limit(max_limit)
        break
    except OverflowError:
        max_limit = max_limit // 2


def count_articles(csv_path: Path) -> int:
    """
    Đếm số dòng dữ liệu trong articles.csv
    - Bỏ qua header
    - Bỏ qua dòng rỗng (nếu có)
    """
    if not csv_path.exists():
        return 0

    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.reader(f)
        # bỏ header (nếu có)
        next(reader, None)

        count = 0
        for row in reader:
            # row là list các cột, bỏ dòng rỗng hoàn toàn
            if row and any(col.strip() for col in row):
                count += 1
        return count


def main():
    results = {}

    for site_folder in sorted(ROOT.iterdir()):
        if site_folder.is_dir():
            csv_file = site_folder / "articles.csv"
            num_articles = count_articles(csv_file)
            results[site_folder.name] = num_articles

    print("SỐ BÀI BÁO THU ĐƯỢC THEO TỪNG BÁO:")
    for name, count in results.items():
        print(f"{name:25} : {count}")

    total = sum(results.values())
    print("\nTỔNG SỐ BÀI BÁO:", total)


if __name__ == "__main__":
    main()

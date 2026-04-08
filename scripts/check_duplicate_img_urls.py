import csv
from pathlib import Path

KEY_FIELDS = ("id", "ordering")


def read_keys(csv_path: Path):
    keys = set()
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            article_id = (
                row.get("article_id")
                or row.get("articleId")
                or ""
            ).strip()
            ordering = (
                row.get("sequence_number")
                or row.get("ordering_id")
                or row.get("ordering")
                or row.get("sequence")
                or ""
            ).strip()

            if article_id and ordering:
                keys.add((article_id, ordering))
    return keys


def compare_csv(csv1: Path, csv2: Path):
    keys1 = read_keys(csv1)
    keys2 = read_keys(csv2)

    common = keys1 & keys2
    only_1 = keys1 - keys2
    only_2 = keys2 - keys1

    print(f"CSV 1 total unique records : {len(keys1)}")
    print(f"CSV 2 total unique records : {len(keys2)}")
    print(f"Duplicate records (common): {len(common)}")
    print(f"Only in CSV 1           : {len(only_1)}")
    print(f"Only in CSV 2           : {len(only_2)}")

    return common


if __name__ == "__main__":
    csv_a = Path("/home/dev/BA_workspace/exported_data/vnexpress/final/article_images.csv")
    csv_b = Path("/home/dev/BA_workspace/exported_data/vnexpress/vnexpress/article_images_merged.csv")

    duplicates = compare_csv(csv_a, csv_b)

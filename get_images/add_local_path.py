"""
Scan /mnt/drive2/baoanh_crawler once to build a map from
<article_id>_img_<sequence_number>.<ext> -> full path, then add a local_path
column to one or more CSV files using that map.
"""

import csv
import os
import re
from pathlib import Path

BAOANH_ROOT = Path("/mnt/drive2/baoanh_crawler")
CSV_FILES = [
    Path("/mnt/drive2/laws/article_images_laws_00001.csv"),
    Path("/mnt/drive2/laws/article_images_laws_00002.csv"),
    Path("/mnt/drive2/society/article_images_society_00001.csv"),
    Path("/mnt/drive2/society/article_images_society_00002.csv"),
    Path("/mnt/drive2/society/article_images_society_00003.csv"),
    Path("/mnt/drive2/politics/article_images_politics_00001.csv"),
    Path("/mnt/drive2/politics/article_images_politics_00002.csv"),
    Path("/mnt/drive2/politics/article_images_politics_00003.csv"),
]

# Match UUID-like article_id with sequence number, any extension.
FILENAME_PATTERN = re.compile(
    r"(?P<prefix>[0-9a-fA-F-]{36}_img_\d+)\.(?P<ext>[^./]+)$"
)


def build_path_index(root: Path) -> dict[str, str]:
    """Return mapping from '<article_id>_img_<sequence>' to full path."""
    index: dict[str, str] = {}
    for dirpath, _, filenames in os.walk(root):
        for name in filenames:
            match = FILENAME_PATTERN.match(name)
            if not match:
                continue
            prefix = match.group("prefix")
            if prefix not in index:
                index[prefix] = os.path.join(dirpath, name)
    return index


def append_local_path(index: dict[str, str], src: Path, dst: Path) -> None:
    """Stream input CSV and write output CSV with extra local_path column."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open("r", encoding="utf-8", newline="") as fin, dst.open(
        "w", encoding="utf-8", newline=""
    ) as fout:
        reader = csv.DictReader(fin)
        if reader.fieldnames is None:
            raise RuntimeError("Input CSV is missing a header row")

        fieldnames = reader.fieldnames + ["local_path"]
        writer = csv.DictWriter(fout, fieldnames=fieldnames)
        writer.writeheader()

        for i, row in enumerate(reader, start=1):
            prefix = f"{row['article_id']}_img_{row['sequence_number']}"
            row["local_path"] = index.get(prefix, "")
            writer.writerow(row)
            if i % 500000 == 0:
                print(f"Processed {i:,} rows...")


def main() -> None:
    print(f"Building file index from {BAOANH_ROOT} ...")
    index = build_path_index(BAOANH_ROOT)
    print(f"Indexed {len(index):,} files.")

    for input_csv in CSV_FILES:
        if not input_csv.exists():
            print(f"Skipping missing CSV: {input_csv}")
            continue

        output_csv = input_csv.with_name(input_csv.stem + "_with_local.csv")
        print(f"Processing {input_csv} -> {output_csv} ...")
        append_local_path(index, input_csv, output_csv)

    print("Done.")


if __name__ == "__main__":
    main()

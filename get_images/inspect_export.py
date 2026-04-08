"""
Quick inspection utility for the filtered article images CSV.
Reports file size, record count (excluding header), and the first 5 rows.
"""

import argparse
import csv
from pathlib import Path


def human_size(num_bytes: int) -> str:
    """Return human-friendly size for a byte count."""
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(num_bytes)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{num_bytes} B"


def inspect_csv(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist")

    file_size = path.stat().st_size
    record_count = 0
    first_rows = []

    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        for idx, row in enumerate(reader, start=1):
            record_count = idx
            if idx <= 5:
                first_rows.append(row)

    print(f"File: {path}")
    print(f"Size: {file_size} bytes ({human_size(file_size)})")
    print(f"Records (excluding header): {record_count}")
    if header is not None:
        print(f"Header: {header}")
    print("First 5 rows:")
    for row in first_rows:
        print(row)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--file",
        default="/mnt/drive2/laws/article_images_laws_00001.csv",
        help="Path to the CSV file to inspect (default: %(default)s)",
    )
    args = parser.parse_args()
    inspect_csv(Path(args.file))


if __name__ == "__main__":
    main()

import csv
from pathlib import Path
from typing import Dict, List, Tuple

OUTPUT_FILE = "merged_person_names.csv"
INPUT_PATTERN = "*_articles_extracted_person_names.csv"


def load_rows(path: Path) -> List[Tuple[str, str]]:
    rows: List[Tuple[str, str]] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or "article_id" not in reader.fieldnames or "list_names" not in reader.fieldnames:
            raise ValueError(f"File {path} does not have the expected headers (article_id, list_names)")
        for row in reader:
            # Normalize whitespace around values to help detect duplicates.
            article_id = row["article_id"].strip()
            list_names = row["list_names"].strip()
            rows.append((article_id, list_names))
    return rows


def merge_csv_files(directory: Path) -> None:
    csv_files = sorted(directory.glob(INPUT_PATTERN))
    if not csv_files:
        raise SystemExit(f"No CSV files matching pattern {INPUT_PATTERN} were found in {directory}")

    unique_rows: Dict[str, str] = {}
    duplicate_details: List[str] = []

    for csv_file in csv_files:
        for article_id, list_names in load_rows(csv_file):
            existing = unique_rows.get(article_id)
            if existing is None:
                unique_rows[article_id] = list_names
            else:
                if existing != list_names:
                    duplicate_details.append(
                        f"Conflict for article_id {article_id} from {csv_file.name}: existing list differs"
                    )
                else:
                    duplicate_details.append(
                        f"Duplicate row skipped for article_id {article_id} from {csv_file.name}"
                    )

    output_path = directory / OUTPUT_FILE
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["article_id", "list_names"])
        for article_id, list_names in unique_rows.items():
            writer.writerow([article_id, list_names])

    print(f"Merged {len(csv_files)} files into {output_path}")
    print(f"Total unique rows: {len(unique_rows)}")
    if duplicate_details:
        print("Duplicate entries detected:")
        for detail in duplicate_details:
            print(f"  - {detail}")
    else:
        print("No duplicates were found.")


if __name__ == "__main__":
    merge_csv_files(Path(__file__).parent)

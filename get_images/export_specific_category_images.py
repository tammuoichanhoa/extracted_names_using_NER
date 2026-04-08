"""
Export article_images grouped by category into three groups
(laws, politics, society) based on the category lists:

    - categories_law.txt
    - categories_politics.txt
    - categories_society.txt

Records are written to CSV files under /mnt/drive2 in the
subfolders laws/, politics/, society/.

Each CSV file contains at most 2,000,000 records; if a group's
total is not divisible by 2,000,000, the remaining records are
written to the last CSV file of that group.

Categories that do not belong to any of the three groups are
skipped (not exported) for now.
"""

import csv
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, Optional, Set, TextIO

import psycopg2


BASE_DIR = Path(__file__).parent
ENV_PATH = BASE_DIR / ".env"
CATEGORIES_LAW_PATH = BASE_DIR / "categories_law.txt"
CATEGORIES_POLITICS_PATH = BASE_DIR / "categories_politics.txt"
CATEGORIES_SOCIETY_PATH = BASE_DIR / "categories_society.txt"

OUTPUT_BASE = Path("/mnt/drive2")
MAX_ROWS_PER_FILE = 2_000_000

COLUMN_NAMES = [
    "id",
    "article_id",
    "image_path",
    "sequence_number",
    "created_at",
    "category_id",
    "category_name",
]


def load_database_url() -> str:
    """Load DATABASE_URL from the adjacent .env without extra dependencies."""
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == "DATABASE_URL":
                os.environ.setdefault("DATABASE_URL", value.strip().strip('"').strip("'"))
                break

    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        raise RuntimeError("DATABASE_URL not found; ensure exported_data/get_images/.env is present.")
    return db_url


def load_category_list(path: Path) -> Set[str]:
    """
    Load category names from a text file where each line is a category name.
    Blank lines and comment lines starting with '#' are ignored.
    """
    if not path.exists():
        raise FileNotFoundError(f"{path} not found")

    categories: Set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        categories.add(line)
    return categories


@dataclass
class GroupWriter:
    """Manage chunked CSV writing for a single group."""

    name: str
    base_dir: Path
    max_rows_per_file: int
    file_index: int = 1
    rows_in_current_file: int = 0
    file_handle: Optional[TextIO] = None
    writer: Optional[csv.writer] = None

    def _open_new_file(self) -> None:
        if self.file_handle is not None:
            self.file_handle.close()

        group_dir = self.base_dir / self.name
        group_dir.mkdir(parents=True, exist_ok=True)

        filename = f"article_images_{self.name}_{self.file_index:05d}.csv"
        path = group_dir / filename

        f = path.open("w", encoding="utf-8", newline="")
        w = csv.writer(f)
        w.writerow(COLUMN_NAMES)

        self.file_handle = f
        self.writer = w
        self.rows_in_current_file = 0
        self.file_index += 1

    def write_row(self, row: Iterable[object]) -> None:
        if self.writer is None or self.rows_in_current_file >= self.max_rows_per_file:
            self._open_new_file()

        assert self.writer is not None
        self.writer.writerow(row)
        self.rows_in_current_file += 1

    def close(self) -> None:
        if self.file_handle is not None:
            self.file_handle.close()
            self.file_handle = None
            self.writer = None


def copy_and_split_images(
    db_url: str,
    law_categories: Set[str],
    politics_categories: Set[str],
    society_categories: Set[str],
    output_base: Path,
) -> Dict[str, int]:
    """Stream article_images rows from the database and split them into
    three groups: laws, politics, society.

    If a category appears in multiple lists, precedence is:
        laws > politics > society
    so each record is assigned to at most one group.

    Categories that do not belong to any of the three groups are
    skipped (not exported).
    """
    group_writers: Dict[str, GroupWriter] = {
        "laws": GroupWriter("laws", output_base, MAX_ROWS_PER_FILE),
        "politics": GroupWriter("politics", output_base, MAX_ROWS_PER_FILE),
        "society": GroupWriter("society", output_base, MAX_ROWS_PER_FILE),
    }
    counts: Dict[str, int] = {name: 0 for name in group_writers}

    query = """
        SELECT
            ai.id,
            ai.article_id,
            ai.image_path,
            ai.sequence_number,
            ai.created_at,
            a.category_id,
            a.category_name
        FROM article_images ai
        JOIN articles a ON ai.article_id = a.id
        WHERE a.category_name IS NOT NULL
          AND a.category_name <> ''
    """

    with psycopg2.connect(db_url) as conn:
        # Use a server-side cursor to stream results without loading everything into memory.
        with conn.cursor(name="article_images_stream") as cur:
            cur.itersize = 10_000
            cur.execute(query)

            while True:
                rows = cur.fetchmany(10_000)
                if not rows:
                    break

                for row in rows:
                    category_name = row[6]

                    if category_name in law_categories:
                        group_key = "laws"
                    elif category_name in politics_categories:
                        group_key = "politics"
                    elif category_name in society_categories:
                        group_key = "society"
                    else:
                        # Skip categories that do not belong to any of the
                        # selected groups (laws, politics, society) for now.
                        continue

                    writer = group_writers[group_key]
                    writer.write_row(row)
                    counts[group_key] += 1

    for writer in group_writers.values():
        writer.close()

    return counts


def main() -> None:
    db_url = load_database_url()

    law_categories = load_category_list(CATEGORIES_LAW_PATH)
    politics_categories = load_category_list(CATEGORIES_POLITICS_PATH)
    society_categories = load_category_list(CATEGORIES_SOCIETY_PATH)

    if not law_categories and not politics_categories and not society_categories:
        raise RuntimeError(
            "No categories found in any of categories_law.txt, "
            "categories_politics.txt, or categories_society.txt"
        )

    OUTPUT_BASE.mkdir(parents=True, exist_ok=True)

    counts = copy_and_split_images(
        db_url=db_url,
        law_categories=law_categories,
        politics_categories=politics_categories,
        society_categories=society_categories,
        output_base=OUTPUT_BASE,
    )

    summary = ", ".join(f"{group}: {count}" for group, count in sorted(counts.items()))
    print(f"✅ Exported article_images by category groups to {OUTPUT_BASE}")
    print(f"   Records per group -> {summary}")


if __name__ == "__main__":
    main()

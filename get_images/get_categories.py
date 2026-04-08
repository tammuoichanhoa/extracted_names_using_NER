"""
Fetch unique category names from the PostgreSQL database defined in .env
and filter ones related to law, politics, and society.
"""

import os
import unicodedata
from pathlib import Path
from typing import Dict, Iterable, Set

import psycopg2
from psycopg2 import sql


ENV_PATH = Path(__file__).with_name(".env")

# Keywords are kept unaccented and lowercased so we can compare after stripping accents.
CATEGORY_KEYWORDS: Dict[str, tuple[str, ...]] = {
    "law": ("phap luat", "phapluat", "phap ly", "an ninh", "an ninh trat tu", "cong ly"),
    "politics": ("chinh tri", "thoi su", "thoi-su", "politics"),
    "society": ("xa hoi", "xahoi", "doi song", "doisong", "social"),
}


def load_database_url() -> str:
    """
    Load DATABASE_URL from .env sitting next to this script.
    We avoid an extra dependency by parsing the single-line env file manually.
    """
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


def normalize(text: str) -> str:
    """Lowercase, strip accents, and collapse whitespace for reliable keyword matching."""
    decomposed = unicodedata.normalize("NFD", text)
    without_accents = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    cleaned = without_accents.replace("-", " ").replace("_", " ")
    return " ".join(cleaned.lower().split())


def detect_category_source(cursor) -> tuple[str, str]:
    """
    Decide which table/column to pull category names from.
    Prefer a categories table if it exists and has a name-like column,
    otherwise fall back to articles.category_name.
    """
    cursor.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'categories'
          AND column_name ILIKE '%name%'
        ORDER BY ordinal_position
        LIMIT 1;
        """
    )
    row = cursor.fetchone()
    if row:
        return "categories", row[0]
    return "articles", "category_name"


def fetch_category_names(db_url: str) -> Set[str]:
    """Return a set of unique category names from the database."""
    with psycopg2.connect(db_url) as conn, conn.cursor() as cur:
        table, column = detect_category_source(cur)
        query = sql.SQL(
            "SELECT DISTINCT {col} FROM {tbl} WHERE {col} IS NOT NULL AND {col} <> ''"
        ).format(col=sql.Identifier(column), tbl=sql.Identifier(table))
        cur.execute(query)
        return {row[0].strip() for row in cur.fetchall() if row[0]}


def filter_categories(categories: Iterable[str]) -> Dict[str, Set[str]]:
    """Group categories by topic based on keyword matches."""
    matched: Dict[str, Set[str]] = {key: set() for key in CATEGORY_KEYWORDS}
    for original in categories:
        normalized = normalize(original)
        for topic, keywords in CATEGORY_KEYWORDS.items():
            if any(keyword in normalized for keyword in keywords):
                matched[topic].add(original)
    return matched


def save_categories_per_topic(matched: Dict[str, Set[str]], base_dir: Path) -> None:
    """
    Save categories for each topic (law, politics, society) into separate files
    next to this script.

    The files are named categories_<topic>.txt and contain one category name per line,
    sorted alphabetically.
    """
    for topic, items in matched.items():
        path = base_dir / f"categories_{topic}.txt"
        lines = sorted(items)
        path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    db_url = load_database_url()
    categories = fetch_category_names(db_url)
    matched = filter_categories(categories)

    # Print a summary to stdout (for logging / inspection) ...
    print(f"Found {len(categories)} unique categories\n")
    for topic, items in matched.items():
        print(f"{topic.capitalize()} ({len(items)}):")
        for name in sorted(items):
            print(f"  - {name}")
        print()

    # ... and also persist each topic's categories into its own file.
    save_categories_per_topic(matched, Path(__file__).parent)


if __name__ == "__main__":
    main()

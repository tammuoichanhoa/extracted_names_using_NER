"""Load merged_person_names.csv into the target database table.

The script expects the destination table to expose the following columns:
    id SERIAL/BIGSERIAL (managed by the database)
    article_id TEXT/VARCHAR (unique id of the article)
    list_raw_names JSON/TEXT (JSON encoded list of raw names)
    list_abbr_names JSON/TEXT (JSON encoded list of abbreviated names)

Connection arguments can be provided either through CLI flags or the
environment variables DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, DB_TABLE.

"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
from pathlib import Path
from typing import Generator, Iterable, List, Sequence, Tuple

import psycopg2
from psycopg2.extras import execute_batch


DEFAULT_CSV_PATH = Path(__file__).with_name("merged_person_names.csv")
TABLE_NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?$")

 
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
        
    # export DB_HOST=localhost
    # export DB_PORT=5432
    # export DB_NAME=nerdb
    # export DB_USER=neruser
    # export DB_PASSWORD=nerpass
    # export DB_TABLE=person_names
    parser.add_argument(
        "--csv-path",
        type=Path,
        default=DEFAULT_CSV_PATH,
        help="Path to merged_person_names.csv (default: alongside this script)",
    )
    parser.add_argument("--db-host", default=os.getenv("DB_HOST", "localhost"))
    parser.add_argument("--db-port", type=int, default=int(os.getenv("DB_PORT", "5432")))
    parser.add_argument("--db-name", default=os.getenv("DB_NAME"))
    parser.add_argument("--db-user", default=os.getenv("DB_USER"))
    parser.add_argument("--db-password", default=os.getenv("DB_PASSWORD"))
    parser.add_argument(
        "--table",
        default=os.getenv("DB_TABLE", "person_names"),
        help="Destination table name (optionally schema.table)",
    )
    parser.add_argument("--batch-size", type=int, default=500, help="Number of rows inserted per batch")
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Truncate the destination table before inserting new data",
    )
    parser.add_argument(
        "--dump-csv",
        type=Path,
        help="If provided, dump table data into this CSV instead of loading from --csv-path",
    )
    parser.add_argument(
        "--dump-fetch-size",
        type=int,
        default=2000,
        help="Number of rows fetched per batch while dumping (server-side cursor). Ignored if --dump-csv is unset.",
    )
    return parser.parse_args()

def validate_table_name(table: str) -> str:
    if not table:
        raise ValueError("Table name cannot be empty")
    if not TABLE_NAME_PATTERN.fullmatch(table):
        raise ValueError(
            "Table name must match ^[A-Za-z_][A-Za-z0-9_]*(?:\\.[A-Za-z_][A-Za-z0-9_]*)?$ to avoid SQL injection"
        )
    return table


def parse_name_list(raw_value: str) -> List[str]:
    clean_value = (raw_value or "").strip()
    if not clean_value:
        return []
    try:
        parsed = json.loads(clean_value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON array of names: {raw_value}") from exc
    if not isinstance(parsed, list):
        raise ValueError(f"list_names must be a JSON array, got: {parsed!r}")
    return [str(name).strip() for name in parsed if str(name).strip()]


def is_abbreviation(name: str) -> bool:
    candidate = name.strip()
    if not candidate:
        return False
    if "." in candidate:
        return True
    tokens = candidate.split()
    return tokens and all(len(token) == 1 for token in tokens)


def unique_preserving_order(values: Iterable[str]) -> List[str]:
    seen = set()
    result: List[str] = []
    for value in values:
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def generate_initial_abbreviation(name: str) -> str:
    candidate = name.strip()
    if not candidate:
        return ""
    initials: List[str] = []
    for token in re.split(r"\s+", candidate):
        if not token:
            continue
        for char in token:
            if char.isalpha():
                initials.append(char.upper())
                break
    if len(initials) < 2:
        return ""
    abbr = " ".join(f"{initial}." for initial in initials).rstrip(".")
    return abbr


def build_abbreviation_list(names: Sequence[str]) -> List[str]:
    abbreviations: List[str] = []
    for name in names:
        if is_abbreviation(name):
            abbreviations.append(name)
            continue
        generated = generate_initial_abbreviation(name)
        if generated:
            abbreviations.append(generated)
    return unique_preserving_order(abbreviations)


def iter_rows(csv_path: Path) -> Generator[Tuple[str, str, str], None, None]:
    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or "article_id" not in reader.fieldnames or "list_names" not in reader.fieldnames:
            raise ValueError("Input CSV must contain article_id and list_names headers")
        for index, row in enumerate(reader, start=2):
            article_id = (row.get("article_id") or "").strip()
            if not article_id:
                raise ValueError(f"Missing article_id at CSV line {index}")
            names = parse_name_list(row.get("list_names") or "")
            abbr_names = build_abbreviation_list(names)
            raw_json = json.dumps(names, ensure_ascii=False)
            abbr_json = json.dumps(abbr_names, ensure_ascii=False)
            yield (article_id, raw_json, abbr_json)


def batched(iterable: Iterable[Tuple[str, str, str]], size: int) -> Generator[List[Tuple[str, str, str]], None, None]:
    batch: List[Tuple[str, str, str]] = []
    for row in iterable:
        batch.append(row)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def truncate_table(cursor, table: str) -> None:
    cursor.execute(f"TRUNCATE TABLE {table} RESTART IDENTITY")


def insert_rows(connection, table: str, rows: Iterable[Tuple[str, str, str]], batch_size: int) -> int:
    total = 0
    insert_query = f"INSERT INTO {table} (article_id, list_raw_names, list_abbr_names) VALUES (%s, %s, %s)"
    with connection.cursor() as cursor:
        for batch in batched(rows, batch_size):
            execute_batch(cursor, insert_query, batch)
            total += len(batch)
        connection.commit()
    return total


def dump_table_to_csv(connection, table: str, csv_path: Path, fetch_size: int) -> int:
    csv_path = csv_path.resolve()
    if csv_path.parent:
        csv_path.parent.mkdir(parents=True, exist_ok=True)
    query = f"SELECT article_id, list_raw_names, list_abbr_names FROM {table} ORDER BY article_id"
    dumped = 0
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["article_id", "list_raw_names", "list_abbr_names"])
        # Use a named cursor for server-side iteration to keep memory usage low
        with connection.cursor(name="dump_cursor") as cursor:
            cursor.itersize = max(1, fetch_size)
            cursor.execute(query)
            for row in cursor:
                writer.writerow(row)
                dumped += 1
    connection.commit()
    return dumped


def main() -> None:
    args = parse_args()
    csv_path = args.csv_path.resolve()
    table = validate_table_name(args.table)

    connection = psycopg2.connect(
        host=args.db_host,
        port=args.db_port,
        dbname=args.db_name,
        user=args.db_user,
        password=args.db_password,
    )

    try:
        if args.dump_csv:
            total_rows = dump_table_to_csv(connection, table, args.dump_csv, args.dump_fetch_size)
            action = "Dumped"
        else:
            if not csv_path.exists():
                raise SystemExit(f"CSV file not found: {csv_path}")
            with connection.cursor() as cursor:
                if args.truncate:
                    truncate_table(cursor, table)
                    connection.commit()
            total_rows = insert_rows(connection, table, iter_rows(csv_path), args.batch_size)
            action = "Inserted"
    finally:
        connection.close()

    if args.dump_csv:
        print(f"{action} {total_rows} rows from {table} into {args.dump_csv.resolve()}")
    else:
        print(f"{action} {total_rows} rows from {csv_path} into {table}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
import csv
import os
from pathlib import Path
from urllib.parse import urlparse

CSV_IN = "./lastest_news/article_images.csv"
CSV_OUT = "./lastest_news/article_images_with_status.csv"
DOWNLOADED_DIR = Path("/data/latest_news_images/24_01_2025/lastest_news_updated")

def figure_extension(url: str) -> str:
    parsed = urlparse(url)
    basename = os.path.basename(parsed.path.rstrip("/"))
    _, ext = os.path.splitext(basename)
    ext = ext.lower()
    if ext and len(ext) <= 6 and ext[0] == "." and ext[1:].isalnum():
        return ext
    return ".jpg"

def build_filename(article_id: str, ordering: str, url: str) -> str:
    ext = figure_extension(url)
    safe_article_id = article_id.strip().replace(" ", "_")
    safe_ordering = ordering.strip().replace(" ", "_")
    return f"{safe_article_id}_img_{safe_ordering}{ext}"

with open(CSV_IN, newline="", encoding="utf-8") as fin, \
     open(CSV_OUT, "w", newline="", encoding="utf-8") as fout:
    reader = csv.DictReader(fin)
    fieldnames = reader.fieldnames + ["status"]
    writer = csv.DictWriter(fout, fieldnames=fieldnames)
    writer.writeheader()

    for row in reader:
        image_url = (row.get("image_path") or row.get("url") or "").strip()
        article_id = (row.get("article_id") or row.get("articleId") or "").strip()
        ordering = (
            row.get("sequence_number")
            or row.get("ordering_id")
            or row.get("ordering")
            or row.get("sequence")
            or ""
        ).strip()

        if not (image_url and article_id and ordering):
            row["status"] = "error"
        else:
            filename = build_filename(article_id, ordering, image_url)
            if (DOWNLOADED_DIR / filename).exists():
                row["status"] = "downloaded"
            else:
                row["status"] = "not_downloaded"

        writer.writerow(row)

print("Wrote:", CSV_OUT)

#!/usr/bin/env python3
"""Download mp4 videos for Nhân Dân articles listed inside exported CSVs."""

from __future__ import annotations

import argparse
import csv
import os
import sys
import re
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from typing import Dict, Iterable, List, Sequence
from urllib.parse import urlparse

import requests
from requests import Response
from requests.exceptions import RequestException

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ARTICLE_VIDEOS = BASE_DIR / "nguoiquansat" / "article_videos.csv"
DEFAULT_ARTICLES = BASE_DIR / "nguoiquansat" / "articles.csv"
DEFAULT_OUTPUT_DIR = Path("/mnt/drive2/baoanh_crawler_videos/nguoiquansat")
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
MP4_PATTERN = re.compile(
    r"https?://[^\s\"'<>]+?\.mp4(?:\?[^\s\"'<>]+)?",
    re.IGNORECASE,
)


def configure_csv_field_limit() -> None:
    """Bump csv.field_size_limit to avoid errors with very large HTML fields."""
    target_limit = int(1e9)
    try:
        csv.field_size_limit(target_limit)
    except OverflowError:
        csv.field_size_limit(sys.maxsize)


configure_csv_field_limit()


@dataclass
class ArticleVideoJob:
    article_id: str
    url: str


def read_article_ids(csv_path: Path, limit: int | None) -> List[str]:
    ordered_ids: List[str] = []
    seen = set()
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            article_id = (row.get("article_id") or "").strip()
            if not article_id or article_id in seen:
                continue
            seen.add(article_id)
            ordered_ids.append(article_id)
            if limit and len(ordered_ids) >= limit:
                break
    return ordered_ids


def read_article_urls(csv_path: Path, target_ids: Sequence[str]) -> Dict[str, str]:
    target_set = set(target_ids)
    url_map: Dict[str, str] = {}
    if not target_set:
        return url_map

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            article_id = (row.get("id") or "").strip()
            if article_id not in target_set:
                continue
            article_url = (row.get("url") or "").strip()
            if article_url:
                url_map[article_id] = article_url
            if len(url_map) == len(target_set):
                break

    return url_map


def sanitize_component(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", value)
    return safe.strip("_") or "file"


def build_destination_path(
    article_id: str,
    index: int,
    video_url: str,
    output_dir: Path,
) -> Path:
    parsed = urlparse(video_url)
    basename = os.path.basename(parsed.path.rstrip("/")) or "video.mp4"
    if not basename.lower().endswith(".mp4"):
        basename = f"{basename}.mp4"

    filename = f"{sanitize_component(article_id)}_{index:02d}_{sanitize_component(basename)}"
    return output_dir / filename


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
        }
    )
    return session


def fetch_article_html(
    url: str,
    session: requests.Session,
    timeout: float,
) -> str:
    response: Response = session.get(url, timeout=timeout)
    response.raise_for_status()
    response.encoding = response.encoding or "utf-8"
    return response.text


def extract_mp4_links(html: str) -> List[str]:
    # normalize escaped characters to avoid missing URLs embedded inside JSON blobs
    search_space = unescape(html).replace("\\/", "/")
    seen = set()
    results: List[str] = []
    for match in MP4_PATTERN.finditer(search_space):
        candidate = match.group(0)
        candidate = candidate.rstrip("',\")>; ]}")
        if candidate.startswith("//"):
            candidate = "https:" + candidate
        if not candidate.lower().startswith("http"):
            continue
        if candidate not in seen:
            seen.add(candidate)
            results.append(candidate)
    return results


def ensure_output_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def download_video(
    video_url: str,
    destination: Path,
    session: requests.Session,
    timeout: float,
    overwrite: bool,
) -> bool:
    if destination.exists() and not overwrite:
        print(f"[skip] {destination.name} already exists")
        return False

    tmp_path = destination.with_suffix(destination.suffix + ".part")
    ensure_output_dir(destination.parent)

    try:
        with session.get(video_url, stream=True, timeout=timeout) as resp:
            resp.raise_for_status()
            with tmp_path.open("wb") as handle:
                for chunk in resp.iter_content(chunk_size=1024 * 128):
                    if chunk:
                        handle.write(chunk)
        tmp_path.replace(destination)
        print(f"[ok] {video_url} -> {destination}")
        return True
    except RequestException as exc:
        if tmp_path.exists():
            tmp_path.unlink()
        print(f"[error] Failed to download {video_url}: {exc}", file=sys.stderr)
        return False


def build_jobs(article_ids: Sequence[str], url_map: Dict[str, str]) -> Iterable[ArticleVideoJob]:
    for article_id in article_ids:
        url = url_map.get(article_id)
        if not url:
            print(f"[warn] Missing URL for article_id={article_id}", file=sys.stderr)
            continue
        yield ArticleVideoJob(article_id=article_id, url=url)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Download Nhân Dân mp4 files by combining article_videos.csv with "
            "articles.csv to locate article URLs and parsing each page for video links."
        )
    )
    parser.add_argument(
        "--article-videos",
        type=Path,
        default=DEFAULT_ARTICLE_VIDEOS,
        help=f"Path tới file article_videos.csv (default: %(default)s)",
    )
    parser.add_argument(
        "--articles",
        type=Path,
        default=DEFAULT_ARTICLES,
        help=f"Path tới file articles.csv (default: %(default)s)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Thư mục lưu video mp4 (default: %(default)s)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Chỉ xử lý N article_id đầu tiên (debug).",
    )
    parser.add_argument(
        "--request-timeout",
        type=float,
        default=30.0,
        help="Timeout (giây) cho mỗi request HTTP (default: %(default)s).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Tải lại video ngay cả khi file đã tồn tại.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    if not args.article_videos.is_file():
        print(f"File not found: {args.article_videos}", file=sys.stderr)
        return 1
    if not args.articles.is_file():
        print(f"File not found: {args.articles}", file=sys.stderr)
        return 1

    article_ids = read_article_ids(args.article_videos, args.limit)
    if not article_ids:
        print("Không tìm thấy article_id nào trong article_videos.csv", file=sys.stderr)
        return 1

    url_map = read_article_urls(args.articles, article_ids)
    jobs = list(build_jobs(article_ids, url_map))
    if not jobs:
        print("Không tìm thấy URL tương ứng cho bất kỳ article_id nào.", file=sys.stderr)
        return 1

    ensure_output_dir(args.output_dir)
    session = build_session()

    downloaded = 0
    skipped_existing = 0
    missing_videos = 0

    for job in jobs:
        try:
            html = fetch_article_html(job.url, session, args.request_timeout)
        except RequestException as exc:
            print(
                f"[error] Không tải được trang {job.url} ({job.article_id}): {exc}",
                file=sys.stderr,
            )
            continue

        video_links = extract_mp4_links(html)
        if not video_links:
            print(
                f"[warn] Không tìm thấy video mp4 trong bài viết {job.url}",
                file=sys.stderr,
            )
            missing_videos += 1
            continue

        for idx, video_url in enumerate(video_links, start=1):
            destination = build_destination_path(
                job.article_id,
                idx,
                video_url,
                args.output_dir,
            )
            if destination.exists() and not args.overwrite:
                skipped_existing += 1
                print(f"[skip] {destination} đã tồn tại")
                continue
            if download_video(
                video_url,
                destination,
                session,
                args.request_timeout,
                args.overwrite,
            ):
                downloaded += 1

    print(
        f"Done. downloaded={downloaded}, skipped_existing={skipped_existing}, "
        f"articles_without_video={missing_videos}",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

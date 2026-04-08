
#!/usr/bin/env python3
"""Download VTV m3u8 videos listed inside exported CSVs by using FFmpeg."""
from __future__ import annotations

import argparse
import csv
import os
import posixpath
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from typing import Dict, Iterable, List, Sequence
from urllib.parse import urljoin, urlparse

import requests
from requests import Response
from requests.exceptions import RequestException

BASE_DIR = Path(__file__).resolve().parent
ARTICLES_DIR ="vietnamplus"
DEFAULT_ARTICLE_VIDEOS = BASE_DIR / ARTICLES_DIR / "article_videos.csv"
DEFAULT_ARTICLES = BASE_DIR / ARTICLES_DIR / "articles.csv"
DEFAULT_OUTPUT_DIR = Path(f"/mnt/drive2/baoanh_crawler_videos/{ARTICLES_DIR}")
DEFAULT_FFMPEG = "ffmpeg"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
STREAM_PATTERN = re.compile(
    r"https?://[^\s\"'<>]+?\.(?:m3u8|mp4)(?:\?[^\s\"'<>]+)?",
    re.IGNORECASE,
)


@dataclass
class ArticleJob:
    article_id: str
    url: str
    fallback_videos: Sequence[str]


@dataclass
class VideoDownloadTask:
    article_id: str
    video_url: str
    destination: Path
    referer: str


def configure_csv_field_limit(min_limit: int = 100_000_000) -> None:
    """Increase CSV field size limit to avoid crashes with large content blobs."""

    try:
        current = csv.field_size_limit()
        if current >= min_limit:
            return
    except Exception:
        current = 0

    new_limit = min(int(1e9), sys.maxsize)
    while new_limit > min_limit:
        try:
            csv.field_size_limit(new_limit)
            return
        except (OverflowError, ValueError):
            new_limit //= 2

    try:
        csv.field_size_limit(min_limit)
    except Exception:
        pass


def read_article_ids_and_videos(
    csv_path: Path,
    limit: int | None,
) -> tuple[List[str], Dict[str, List[str]]]:
    ordered_ids: List[str] = []
    fallback_map: Dict[str, List[str]] = {}
    seen: set[str] = set()

    configure_csv_field_limit()

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            article_id = (row.get("article_id") or "").strip()
            if not article_id:
                continue

            video_path = (row.get("video_path") or "").strip()
            if article_id in seen or not limit or len(ordered_ids) < limit:
                bucket = fallback_map.setdefault(article_id, [])
                if video_path:
                    bucket.append(video_path)
            else:
                # limit reached and this is a new article -> skip storing video info
                continue

            if article_id not in seen:
                seen.add(article_id)
                ordered_ids.append(article_id)

    return ordered_ids, fallback_map


def read_article_urls(csv_path: Path, target_ids: Sequence[str]) -> Dict[str, str]:
    target_set = set(target_ids)
    url_map: Dict[str, str] = {}
    if not target_set:
        return url_map

    configure_csv_field_limit()

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            article_id = (row.get("id") or "").strip()
            if article_id not in target_set:
                continue
            url = (row.get("url") or "").strip()
            if url:
                url_map[article_id] = url
            if len(url_map) == len(target_set):
                break

    return url_map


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


def normalize_m3u8_candidate(candidate: str, page_url: str) -> str | None:
    candidate = candidate.strip()
    if not candidate:
        return None
    if candidate.startswith("//"):
        return "https:" + candidate
    if candidate.startswith("/"):
        parsed = urlparse(page_url)
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}{candidate}"
        return None
    if not candidate.lower().startswith("http"):
        return urljoin(page_url, candidate)
    return candidate


def extract_stream_links(html: str, page_url: str) -> List[str]:
    search_space = unescape(html).replace("\\/", "/")
    seen = set()
    results: List[str] = []
    for match in STREAM_PATTERN.finditer(search_space):
        candidate = match.group(0)
        candidate = candidate.rstrip("',\")>; ]}")
        normalized = normalize_m3u8_candidate(candidate, page_url)
        if not normalized:
            continue
        if normalized not in seen:
            seen.add(normalized)
            results.append(normalized)
    return results


def sanitize_component(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", value)
    safe = safe.strip("._")
    return safe or "file"


def infer_video_basename(video_url: str) -> str:
    parsed = urlparse(video_url)
    path = parsed.path.rstrip("/")
    basename = posixpath.basename(path) if path else ""

    if basename.lower().endswith(".m3u8"):
        parent = posixpath.basename(posixpath.dirname(path))
        if parent:
            basename = parent
        else:
            basename = basename[: -len(".m3u8")] or "video"

    if not basename.lower().endswith(".mp4"):
        basename = f"{basename}.mp4" if basename else "video.mp4"

    return sanitize_component(basename)


def build_destination_path(
    article_id: str,
    index: int,
    video_url: str,
    output_dir: Path,
) -> Path:
    prefix = sanitize_component(article_id)
    basename = infer_video_basename(video_url)
    filename = f"{prefix}_{index:02d}_{basename}"
    return output_dir / filename


def ensure_output_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def download_with_ffmpeg(
    video_url: str,
    destination: Path,
    ffmpeg_path: str,
    overwrite: bool,
    referer: str | None = None,
) -> bool:
    if destination.exists() and not overwrite:
        print(f"[skip] {destination} đã tồn tại")
        return False

    ensure_output_dir(destination.parent)
    tmp_path = destination.with_suffix(destination.suffix + ".part")
    if tmp_path.exists():
        tmp_path.unlink()

    headers = []
    if referer:
        headers.append(f"Referer: {referer}")
    headers.append(f"User-Agent: {USER_AGENT}")
    header_arg = "".join(f"{line}\r\n" for line in headers)

    cmd = [
        ffmpeg_path,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-headers",
        header_arg,
        "-i",
        video_url,
        "-c",
        "copy",
        "-bsf:a",
        "aac_adtstoasc",
        "-movflags",
        "+faststart",
        "-f",
        "mp4",
        str(tmp_path),
    ]

    try:
        result = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        print(
            f"[error] Không tìm thấy FFmpeg tại '{ffmpeg_path}'.",
            file=sys.stderr,
        )
        return False

    if result.returncode != 0:
        if tmp_path.exists():
            tmp_path.unlink()
        stderr_output = (result.stderr or "").strip()
        print(
            f"[error] FFmpeg thất bại khi tải {video_url}: {stderr_output}",
            file=sys.stderr,
        )
        return False

    tmp_path.replace(destination)
    print(f"[ok] {video_url} -> {destination}")
    return True


def build_jobs(
    article_ids: Sequence[str],
    url_map: Dict[str, str],
    fallback_map: Dict[str, List[str]],
) -> Iterable[ArticleJob]:
    for article_id in article_ids:
        url = url_map.get(article_id)
        if not url:
            print(f"[warn] Không tìm thấy URL cho article_id={article_id}", file=sys.stderr)
            continue
        fallback = fallback_map.get(article_id, [])
        yield ArticleJob(article_id=article_id, url=url, fallback_videos=fallback)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Đọc article_videos.csv + articles.csv và tải video m3u8 bằng FFmpeg."
        )
    )
    parser.add_argument(
        "--article-videos",
        type=Path,
        default=DEFAULT_ARTICLE_VIDEOS,
        help="Đường dẫn tới file article_videos.csv (default: %(default)s).",
    )
    parser.add_argument(
        "--articles",
        type=Path,
        default=DEFAULT_ARTICLES,
        help="Đường dẫn tới file articles.csv (default: %(default)s).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Thư mục lưu video MP4 (default: %(default)s).",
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
        help="Timeout (giây) cho các request HTTP (default: %(default)s).",
    )
    parser.add_argument(
        "--ffmpeg-path",
        type=str,
        default=DEFAULT_FFMPEG,
        help="Đường dẫn tới binary FFmpeg (default: %(default)s).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Ghi đè file đã tồn tại.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=12,
        help="Số tiến trình FFmpeg chạy song song (default: %(default)s).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    if not args.article_videos.is_file():
        print(f"File không tồn tại: {args.article_videos}", file=sys.stderr)
        return 1
    if not args.articles.is_file():
        print(f"File không tồn tại: {args.articles}", file=sys.stderr)
        return 1
    if args.max_workers < 1:
        print("--max-workers phải >= 1", file=sys.stderr)
        return 1

    article_ids, fallback_map = read_article_ids_and_videos(
        args.article_videos,
        args.limit,
    )
    if not article_ids:
        print("Không tìm thấy article_id trong article_videos.csv", file=sys.stderr)
        return 1

    url_map = read_article_urls(args.articles, article_ids)
    jobs = list(build_jobs(article_ids, url_map, fallback_map))
    if not jobs:
        print("Không tìm thấy URL tương ứng cho bất kỳ article_id nào.", file=sys.stderr)
        return 1

    ensure_output_dir(args.output_dir)
    session = build_session()

    downloaded = 0
    skipped_existing = 0
    missing_videos = 0
    failed_downloads = 0
    download_tasks: List[VideoDownloadTask] = []

    for job in jobs:
        try:
            html = fetch_article_html(job.url, session, args.request_timeout)
        except RequestException as exc:
            print(
                f"[error] Không tải được trang {job.url} ({job.article_id}): {exc}",
                file=sys.stderr,
            )
            continue

        video_links = extract_stream_links(html, job.url)
        if not video_links and job.fallback_videos:
            print(
                f"[warn] Không tìm thấy link video trong HTML, sử dụng dữ liệu article_videos cho {job.article_id}",
                file=sys.stderr,
            )
            video_links = list(dict.fromkeys(job.fallback_videos))

        if not video_links:
            print(
                f"[warn] Không tìm thấy video trong bài viết {job.url}",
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
            download_tasks.append(
                VideoDownloadTask(
                    article_id=job.article_id,
                    video_url=video_url,
                    destination=destination,
                    referer=job.url,
                )
            )

    if download_tasks:
        with ThreadPoolExecutor(max_workers=args.max_workers) as executor:
            future_to_task = {
                executor.submit(
                    download_with_ffmpeg,
                    task.video_url,
                    task.destination,
                    args.ffmpeg_path,
                    args.overwrite,
                    task.referer,
                ): task
                for task in download_tasks
            }
            for future in as_completed(future_to_task):
                task = future_to_task[future]
                try:
                    if future.result():
                        downloaded += 1
                    else:
                        failed_downloads += 1
                except Exception as exc:
                    failed_downloads += 1
                    print(
                        f"[error] Lỗi không mong đợi khi tải {task.video_url}: {exc}",
                        file=sys.stderr,
                    )

    print(
        f"Done. downloaded={downloaded}, skipped_existing={skipped_existing}, "
        f"articles_without_video={missing_videos}, failed={failed_downloads}",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

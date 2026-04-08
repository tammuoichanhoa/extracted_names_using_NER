#!/usr/bin/env python3
"""Download YouTube videos listed in article_videos.csv using yt-dlp."""

from __future__ import annotations

import argparse
import csv
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ARTICLE_VIDEOS = BASE_DIR / "thoibao" / "article_videos.csv"
DEFAULT_OUTPUT_DIR = Path("/mnt/drive2/baoanh_crawler_videos/thoibao")
DEFAULT_YTDLP = "yt-dlp"
DEFAULT_FORMAT = "bv*+ba/b"

YOUTUBE_ID_RE = re.compile(
    r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|embed/|shorts/|v/|live/))"
    r"([A-Za-z0-9_-]{6,})",
    re.IGNORECASE,
)


@dataclass
class VideoJob:
    article_id: str
    sequence: int
    url: str


def configure_csv_field_limit(min_limit: int = 100_000_000) -> None:
    """Increase csv.field_size_limit to avoid errors on large rows."""
    try:
        current = csv.field_size_limit()
    except Exception:
        current = 0

    if current >= min_limit:
        return

    new_limit = min(int(1e9), sys.maxsize)
    while new_limit >= min_limit:
        try:
            csv.field_size_limit(new_limit)
            return
        except (OverflowError, ValueError):
            new_limit //= 2


def extract_youtube_id(url: str) -> str | None:
    match = YOUTUBE_ID_RE.search(url)
    return match.group(1) if match else None


def normalize_youtube_url(raw: str) -> str | None:
    candidate = (raw or "").strip()
    if not candidate:
        return None
    if candidate.startswith("//"):
        candidate = "https:" + candidate
    video_id = extract_youtube_id(candidate)
    if video_id:
        return f"https://www.youtube.com/watch?v={video_id}"
    if candidate.lower().startswith("http"):
        return candidate
    if re.fullmatch(r"[A-Za-z0-9_-]{6,}", candidate):
        return f"https://www.youtube.com/watch?v={candidate}"
    return None


def sanitize_component(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", value)
    safe = safe.strip("._")
    return safe or "video"


def read_jobs(csv_path: Path, limit: int | None) -> List[VideoJob]:
    configure_csv_field_limit()

    jobs: List[VideoJob] = []
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            article_id = (row.get("article_id") or "").strip()
            raw_video = (row.get("video_path") or "").strip()
            if not article_id or not raw_video:
                continue

            url = normalize_youtube_url(raw_video)
            if not url:
                print(
                    f"[warn] Bỏ qua URL không hợp lệ cho article_id={article_id}: {raw_video}",
                    file=sys.stderr,
                )
                continue

            try:
                sequence = int(row.get("sequence_number", 1))
            except (TypeError, ValueError):
                sequence = 1

            jobs.append(VideoJob(article_id=article_id, sequence=sequence, url=url))
            if limit and len(jobs) >= limit:
                break

    return jobs


def build_output_template(job: VideoJob, output_dir: Path) -> Path:
    video_id = extract_youtube_id(job.url)
    base = sanitize_component(job.article_id)
    suffix = f"_{video_id}" if video_id else ""
    filename = f"{base}_{job.sequence:02d}{suffix}.%(ext)s"
    return output_dir / filename


def ensure_output_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def find_existing_file(template: Path) -> Path | None:
    pattern = template.name.replace("%(ext)s", "*")
    matches = sorted(template.parent.glob(pattern))
    return matches[0] if matches else None


def run_yt_dlp(
    yt_dlp_path: str,
    job: VideoJob,
    output_template: Path,
    fmt: str,
    overwrite: bool,
) -> bool:
    cmd = [
        yt_dlp_path,
        job.url,
        "-o",
        str(output_template),
        "-f",
        fmt,
        "--no-part",
        "--restrict-filenames",
    ]
    if not overwrite:
        cmd.append("--no-overwrites")

    result = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if result.returncode == 0:
        print(f"[ok] {job.url} -> {output_template}")
        return True

    print(
        f"[error] yt-dlp failed for {job.url} (article_id={job.article_id}):\n"
        f"{result.stdout}",
        file=sys.stderr,
    )
    return False


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download YouTube videos for Thoibao articles using yt-dlp.",
    )
    parser.add_argument(
        "--article-videos",
        type=Path,
        default=DEFAULT_ARTICLE_VIDEOS,
        help=f"Path tới file article_videos.csv (default: %(default)s)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Thư mục lưu video (default: %(default)s)",
    )
    parser.add_argument(
        "--yt-dlp",
        dest="yt_dlp",
        default=DEFAULT_YTDLP,
        help=f"Đường dẫn yt-dlp (default: %(default)s)",
    )
    parser.add_argument(
        "--format",
        default=DEFAULT_FORMAT,
        help=f"Chuỗi -f cho yt-dlp (default: %(default)s)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Chỉ xử lý N video đầu tiên (debug).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Tải lại ngay cả khi file đã tồn tại.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    if not args.article_videos.is_file():
        print(f"File not found: {args.article_videos}", file=sys.stderr)
        return 1
    if not shutil.which(args.yt_dlp):
        print(f"yt-dlp không tìm thấy tại: {args.yt_dlp}", file=sys.stderr)
        return 1

    jobs = read_jobs(args.article_videos, args.limit)
    if not jobs:
        print("Không tìm thấy job hợp lệ trong article_videos.csv", file=sys.stderr)
        return 1

    ensure_output_dir(args.output_dir)

    downloaded = 0
    skipped = 0
    failed = 0

    for job in jobs:
        output_template = build_output_template(job, args.output_dir)
        existing = find_existing_file(output_template)
        if existing and not args.overwrite:
            skipped += 1
            print(f"[skip] {existing} đã tồn tại")
            continue

        if run_yt_dlp(
            yt_dlp_path=args.yt_dlp,
            job=job,
            output_template=output_template,
            fmt=args.format,
            overwrite=args.overwrite,
        ):
            downloaded += 1
        else:
            failed += 1

    print(
        f"Done. downloaded={downloaded}, skipped_existing={skipped}, failed={failed}",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

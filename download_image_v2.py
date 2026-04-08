#!/usr/bin/env python3
"""Download article images defined inside a CSV manifest (async version)."""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple, Optional

from urllib.parse import urlparse

import aiohttp
from aiohttp import ClientError
from tqdm import tqdm

DEFAULT_OUTPUT_ROOT = Path("/data/latest_news_images/6_02_2026")
DEFAULT_BASE_DIR = Path("/home/dev/BA_workspace/exported_data")
DEFAULT_WORKERS = 40  # concurrency
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0 Safari/537.36"
)


@dataclass
class CsvSource:
    folder: str
    csv_path: Path


@dataclass
class DownloadTask:
    folder: str
    article_id: str
    ordering: str
    url: str
    destination: Path


@dataclass
class ProxyPool:
    proxies: List[str]

    def get(self) -> Optional[str]:
        if not self.proxies:
            return None
        # lấy proxy random để phân tán tải
        return random.choice(self.proxies)


def iter_csv_rows(csv_path: Path) -> Iterable[dict]:
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            yield row


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def figure_extension(url: str) -> str:
    parsed = urlparse(url)
    basename = os.path.basename(parsed.path.rstrip("/"))
    _, ext = os.path.splitext(basename)
    ext = ext.lower()

    # Guard against encoded titles or other junk ending up as the "extension"
    if ext and len(ext) <= 6 and ext[0] == "." and ext[1:].isalnum():
        return ext
    return ".jpg"


def build_filename(article_id: str, ordering: str, url: str) -> str:
    ext = figure_extension(url)
    safe_article_id = article_id.strip().replace(" ", "_")
    safe_ordering = ordering.strip().replace(" ", "_")
    return f"{safe_article_id}_img_{safe_ordering}{ext}"


def discover_sources(base_dir: Path, folders: Sequence[str] | None) -> List[CsvSource]:
    sources: List[CsvSource] = []
    candidates: Sequence[Path]
    if folders:
        candidates = [base_dir / folder for folder in folders]
    else:
        candidates = [
            entry
            for entry in sorted(base_dir.iterdir())
            if entry.is_dir() and (entry / "article_images_with_status.csv").is_file()
        ]

    for entry in candidates:
        csv_path = entry / "article_images_with_status.csv"
        if csv_path.is_file():
            sources.append(CsvSource(folder=entry.name, csv_path=csv_path))
        else:
            print(f"Warning: missing article_images_with_status.csv in {entry}", file=sys.stderr)

    return sources


def gather_tasks(
    sources: Sequence[CsvSource],
    output_root: Path,
    limit: int | None,
) -> Tuple[List[DownloadTask], int, int, int]:
    tasks: List[DownloadTask] = []
    skipped = 0
    invalid = 0
    skipped_status = 0

    for source in sources:
        target_dir = output_root / source.folder
        ensure_dir(target_dir)

        for row in iter_csv_rows(source.csv_path):
            status = (row.get("status") or "").strip().lower()
            if status not in ("not_downloaded", "not downloaded"):
                skipped_status += 1
                continue

            image_url = (row.get("image_path") or row.get("url") or "").strip()
            article_id = (row.get("article_id") or row.get("articleId") or "").strip()
            ordering_id = (
                row.get("sequence_number")
                or row.get("ordering_id")
                or row.get("ordering")
                or row.get("sequence")
                or ""
            ).strip()

            if not (image_url and article_id and ordering_id):
                invalid += 1
                continue

            filename = build_filename(article_id, ordering_id, image_url)
            destination = target_dir / filename

            if destination.exists():
                skipped += 1
                continue

            tasks.append(
                DownloadTask(
                    folder=source.folder,
                    article_id=article_id,
                    ordering=ordering_id,
                    url=image_url,
                    destination=destination,
                )
            )

            if limit and len(tasks) >= limit:
                return tasks, skipped, invalid, skipped_status

    return tasks, skipped, invalid, skipped_status


def calc_backoff_delay(attempt: int, base_delay: float) -> float:
    # exponential backoff + jitter
    return base_delay * (2 ** (attempt - 1)) + random.uniform(0, base_delay)


async def download_one(
    task: DownloadTask,
    session: aiohttp.ClientSession,
    proxy_pool: Optional[ProxyPool],
    retries: int,
    base_delay: float,
    semaphore: asyncio.Semaphore,
) -> Tuple[bool, str]:
    """Download một file với retry + backoff + proxy pool."""

    proxy = proxy_pool.get() if proxy_pool else None

    for attempt in range(1, retries + 1):
        try:
            async with semaphore:
                async with session.get(
                    task.url,
                    proxy=proxy,
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as resp:
                    status = resp.status

                    # Retry với các mã lỗi tạm thời
                    if status in (429, 500, 502, 503, 504):
                        error_msg = f"HTTP {status}"
                        if attempt < retries:
                            await asyncio.sleep(calc_backoff_delay(attempt, base_delay))
                            continue
                        return False, error_msg

                    if status != 200:
                        return False, f"HTTP {status}"

                    # OK → ghi file
                    ensure_dir(task.destination.parent)
                    with task.destination.open("wb") as out_file:
                        async for chunk in resp.content.iter_chunked(1024 * 64):
                            if chunk:
                                out_file.write(chunk)
                    return True, ""

        except (ClientError, asyncio.TimeoutError) as err:
            error_msg = f"{type(err).__name__}: {err}"
            if attempt < retries:
                await asyncio.sleep(calc_backoff_delay(attempt, base_delay))
                continue
            return False, error_msg
        except Exception as err:
            # lỗi bất ngờ khác -> không retry nhiều
            return False, f"{type(err).__name__}: {err}"

    return False, "Unknown error"


async def download_tasks_async(
    tasks: Sequence[DownloadTask],
    workers: int,
    retries: int,
    backoff_base: float,
    proxy_pool: Optional[ProxyPool],
) -> Tuple[int, List[str]]:
    successes = 0
    failures: List[str] = []

    connector = aiohttp.TCPConnector(limit=workers * 2)  # limit connection tổng
    headers = {"User-Agent": USER_AGENT}

    semaphore = asyncio.Semaphore(workers)

    async with aiohttp.ClientSession(connector=connector, headers=headers) as session:
        progress = tqdm(total=len(tasks), desc="Downloading images", unit="img")

        async def runner(task: DownloadTask) -> None:
            nonlocal successes
            ok, error = await download_one(
                task,
                session=session,
                proxy_pool=proxy_pool,
                retries=retries,
                base_delay=backoff_base,
                semaphore=semaphore,
            )
            if ok:
                successes += 1
            else:
                failures.append(f"{task.folder}/{task.destination.name}: {error}")
                if task.destination.exists():
                    try:
                        task.destination.unlink()
                    except OSError:
                        pass
            progress.update(1)

        coros = [runner(task) for task in tasks]
        await asyncio.gather(*coros)
        progress.close()

    return successes, failures


def load_proxy_pool(path: Optional[Path]) -> Optional[ProxyPool]:
    if path is None:
        return None
    if not path.is_file():
        print(f"Warning: proxy file not found: {path}", file=sys.stderr)
        return None
    proxies: List[str] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            proxies.append(line)
    if not proxies:
        print("Warning: proxy file is empty", file=sys.stderr)
        return None
    return ProxyPool(proxies=proxies)


async def async_main(args: argparse.Namespace) -> None:
    output_root = args.output_root.expanduser()
    base_dir = DEFAULT_BASE_DIR
    folders = args.folders

    sources = discover_sources(base_dir, folders)
    if not sources:
        sys.exit("No CSV sources found. Please check the folder names.")

    tasks, skipped, invalid, skipped_status = gather_tasks(
        sources, output_root, args.limit
    )

    if not tasks:
        print(
            "No new downloads scheduled. "
            f"skipped_existing={skipped}, invalid_rows={invalid}, "
            f"skipped_status={skipped_status}"
        )
        return

    proxy_pool = load_proxy_pool(args.proxy_file)

    success, failures = await download_tasks_async(
        tasks,
        workers=args.workers,
        retries=args.retries,
        backoff_base=args.backoff_base,
        proxy_pool=proxy_pool,
    )

    print(
        "Download completed. "
        f"success={success}, scheduled={len(tasks)}, skipped_existing={skipped}, "
        f"invalid_rows={invalid}, skipped_status={skipped_status}, "
        f"failures={len(failures)}"
    )
    if failures:
        print("Failures:")
        for msg in failures:
            print(f"  - {msg}")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download article images defined in a CSV file (async)."
    )
    parser.add_argument(
        "--folders",
        nargs="+",
        default=None,
        help=(
            "Folder names inside exported_data that should be processed. "
            "By default, all folders with article_images_with_status.csv will be used."
        ),
    )
    parser.add_argument(
        "--output-root",
        dest="output_root",
        type=Path,
        default=DEFAULT_OUTPUT_ROOT,
        help="Base directory for downloaded folders (default: %(default)s)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only download the first N images (for testing)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"Max concurrent downloads (default: {DEFAULT_WORKERS})",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=3,
        help="Number of retries per image on failure (default: 3)",
    )
    parser.add_argument(
        "--backoff-base",
        type=float,
        default=0.5,
        help="Base delay (seconds) for exponential backoff (default: 0.5)",
    )
    parser.add_argument(
        "--proxy-file",
        type=Path,
        default=None,
        help=(
            "Optional file containing proxy URLs, one per line. "
            "Example: http://user:pass@host:port"
        ),
    )
    return parser


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()
    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()


'''
15/12/25: crawl images baodautu baothainguyen baoxaydung saigongiaiphong vietnamplus
'''

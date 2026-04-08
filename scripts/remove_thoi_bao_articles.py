import csv
from pathlib import Path
from typing import Iterable, List, Set, Tuple

import psycopg2

# Kết nối PostgreSQL giống merged_db.py
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "user": "crawl",
    "password": "crawl",
}

TARGET_DATABASE = "news_db"


def get_connection(dbname: str):
    conn = psycopg2.connect(dbname=dbname, **DB_CONFIG)
    conn.autocommit = False
    return conn


def chunked(seq: List[str], size: int) -> Iterable[List[str]]:
    for i in range(0, len(seq), size):
        yield seq[i : i + size]


def load_thoibao_identifiers(base_dir: Path) -> Tuple[Set[str], Set[str]]:
    """
    Đọc các file CSV của thoibao và trả về:
      - urls: set tất cả url bài báo
      - article_ids: set tất cả article_id xuất hiện trong 3 file
    """
    urls: Set[str] = set()
    article_ids: Set[str] = set()

    def read_csv(path: Path):
        if not path.is_file():
            return []
        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            return list(reader)

    articles_path = base_dir / "articles.csv"
    images_path = base_dir / "article_images.csv"
    videos_path = base_dir / "article_videos.csv"

    # articles.csv: có cột id và url
    for row in read_csv(articles_path):
        url = (row.get("url") or "").strip()
        if url:
            urls.add(url)
        art_id = (row.get("id") or row.get("article_id") or "").strip()
        if art_id:
            article_ids.add(art_id)

    # article_images.csv: có cột article_id
    for row in read_csv(images_path):
        art_id = (row.get("article_id") or "").strip()
        if art_id:
            article_ids.add(art_id)

    # article_videos.csv: có cột article_id
    for row in read_csv(videos_path):
        art_id = (row.get("article_id") or "").strip()
        if art_id:
            article_ids.add(art_id)

    return urls, article_ids


def find_articles_to_delete(
    conn, urls: Set[str], article_ids: Set[str], batch_size: int = 1000
) -> List[str]:
    """
    Tìm các article.id trong news_db cần xóa,
    dựa trên url hoặc id khớp với dữ liệu từ thoibao.
    Trả về danh sách id (UUID dưới dạng chuỗi).
    """
    cur = conn.cursor()
    ids_to_delete: List[str] = []

    urls_list = list(urls)
    article_ids_list = list(article_ids)

    # Tìm theo url
    for urls_batch in chunked(urls_list, batch_size):
        if not urls_batch:
            continue
        cur.execute(
            """
            SELECT id::text
            FROM articles
            WHERE url = ANY(%s)
            """,
            (urls_batch,),
        )
        ids_to_delete.extend(row[0] for row in cur.fetchall())

    # Tìm theo article_id (id::text)
    for ids_batch in chunked(article_ids_list, batch_size):
        if not ids_batch:
            continue
        cur.execute(
            """
            SELECT id::text
            FROM articles
            WHERE id::text = ANY(%s)
            """,
            (ids_batch,),
        )
        ids_to_delete.extend(row[0] for row in cur.fetchall())

    cur.close()

    # Loại bỏ trùng lặp
    return list(set(ids_to_delete))


def delete_articles(conn, article_ids: List[str], batch_size: int = 1000) -> int:
    """
    Xóa các bài viết trong bảng articles theo id.
    Do có khóa ngoại on delete cascade, image/video sẽ bị xóa theo.
    Trả về tổng số rows bị xóa trong bảng articles.
    """
    if not article_ids:
        return 0

    cur = conn.cursor()
    total_deleted = 0

    for batch in chunked(article_ids, batch_size):
        cur.execute(
            """
            DELETE FROM articles
            WHERE id::text = ANY(%s)
            """,
            (batch,),
        )
        total_deleted += cur.rowcount

    cur.close()
    return total_deleted


def main():
    base_dir = Path(__file__).with_suffix("")  # exported_data/remove_thoi_bao_articles
    thoibao_dir = base_dir.parent / "thoibao"

    if not thoibao_dir.is_dir():
        raise SystemExit(f"Không tìm thấy thư mục thoibao: {thoibao_dir}")

    print(f"Đang đọc dữ liệu từ: {thoibao_dir}")
    urls, article_ids = load_thoibao_identifiers(thoibao_dir)
    print(f" - Số url thoibao: {len(urls)}")
    print(f" - Số article_id thoibao: {len(article_ids)}")

    if not urls and not article_ids:
        print("Không có dữ liệu thoibao để xử lý, dừng.")
        return

    conn = get_connection(TARGET_DATABASE)
    try:
        print("Đang tìm các bài báo trong news_db cần xóa...")
        ids_to_delete = find_articles_to_delete(conn, urls, article_ids)
        print(f" - Số bài báo khớp trong news_db: {len(ids_to_delete)}")

        if not ids_to_delete:
            print("Không tìm thấy bài báo nào để xóa.")
            conn.rollback()
            return

        print("Đang xóa các bài báo (cùng ảnh và video liên quan)...")
        deleted = delete_articles(conn, ids_to_delete)
        conn.commit()
        print(f"Đã xóa {deleted} bài báo từ news_db.")
    except Exception as exc:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()

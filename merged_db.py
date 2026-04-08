import psycopg2
from psycopg2 import sql
from psycopg2.extras import Json

# Thông tin kết nối chung đến PostgreSQL
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "user": "crawl",
    "password": "crawl",
}

# Danh sách các database nguồn (từ bảng bạn đưa)
SOURCE_DATABASES = [
    # "soha",
    # "vietnamnet",
    # "kenh14",
    # "cafef",
    "sggp",
    # "bao24h",
    # "nongnghiepmoitruong",
    # "baoxaydung",
    # "vtv",
    # "vietnamplus",
    # "cafebiz",
    # "giadinhsuckhoedoisong",
    # "baophapluat",
    # "nhandan",
    # "baogialai",
    # "baohaiphong",
    # "daibieunhandan",
    # "tinnhanhchungkhoan",
    # "congly",
    # "baodanang",
    # "baohatinh",
    # "bnews",
    # "hanoimoi",
    # "vneconomy",
    # "nguoiquansat",
    # "baodongkhoi",
    # "baodongnai",
    # "baobinhduong",
    # "baodautu",
    # "baolongan",
    # "genk",
    # "baolaocai",
    # "baocantho",
    # "baobacninh",
    # "baocamau",
    # "baothainguyen",
    # "vietbao",
    # "mattran",
    # "thoibao",
    # "anninhthudo",
    # "baolamdong",
    # "tinnhanhchungkhoan",
    # "dantri",
    "tuoitre",
    "vnexpress"
]

# Tên database đích
TARGET_DATABASE = "news_db"


def get_connection(dbname):
    """Tạo connection đến 1 database cụ thể."""
    conn = psycopg2.connect(dbname=dbname, **DB_CONFIG)
    conn.autocommit = False
    return conn


def get_public_tables(dbname):
    """Lấy danh sách bảng trong schema public của 1 DB."""
    conn = get_connection(dbname)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
        ORDER BY table_name;
        """
    )
    tables = [r[0] for r in cur.fetchall()]
    cur.close()
    conn.close()
    return tables


# Bảng cha cần được copy trước để tránh lỗi khóa ngoại
TABLE_PRIORITY = [
    "categories",
    "articles",
    "article_images",
    "article_videos",
]


def order_tables(tables):
    """Sắp xếp bảng sao cho bảng cha đi trước bảng con."""
    prioritized = [t for t in TABLE_PRIORITY if t in tables]
    remaining = [t for t in tables if t not in prioritized]
    return prioritized + remaining


def copy_table_data(source_db, target_db, table_name, batch_size=5000):
    """
    Copy dữ liệu 1 bảng từ source_db sang target_db.
    Dùng SELECT + INSERT theo batch để tránh ăn quá nhiều RAM.
    Với các bảng có cột article_id, bỏ qua bản ghi nếu bài viết không tồn tại ở DB đích.
    """
    print(f"[*] Copy bảng {table_name} từ {source_db} -> {target_db}")

    src_conn = get_connection(source_db)
    dst_conn = get_connection(target_db)

    src_cur = src_conn.cursor()
    dst_cur = dst_conn.cursor()

    # Lấy toàn bộ cột của bảng
    src_cur.execute(
        sql.SQL("SELECT * FROM {} LIMIT 0").format(sql.Identifier(table_name))
    )
    columns = [desc[0] for desc in src_cur.description]

    # Xác định cột kiểu json/jsonb để chuyển dict -> JSON khi chèn
    src_cur.execute(
        """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = %s
        ORDER BY ordinal_position
        """,
        (table_name,),
    )
    json_indexes = [
        columns.index(col_name)
        for col_name, data_type in src_cur.fetchall()
        if data_type in ("json", "jsonb")
    ]

    def adapt_row(row):
        if not json_indexes:
            return row
        row_list = list(row)
        for idx in json_indexes:
            val = row_list[idx]
            if isinstance(val, (dict, list)):
                row_list[idx] = Json(val)
        return tuple(row_list)

    # Câu lệnh INSERT
    insert_stmt = sql.SQL(
        "INSERT INTO {table} ({cols}) VALUES ({values}) ON CONFLICT DO NOTHING"
    ).format(
        table=sql.Identifier(table_name),
        cols=sql.SQL(", ").join(map(sql.Identifier, columns)),
        values=sql.SQL(", ").join(sql.Placeholder() * len(columns)),
    )

    # Nếu bảng phụ thuộc article_id, lấy danh sách article_id hiện có ở DB đích để lọc
    article_id_idx = columns.index("article_id") if "article_id" in columns else None
    existing_article_ids = None
    if article_id_idx is not None:
        dst_cur.execute("SELECT id FROM articles")
        existing_article_ids = {row[0] for row in dst_cur.fetchall()}
        print(
            f"    Có {len(existing_article_ids)} article ở DB đích, sẽ bỏ qua bản ghi thiếu article_id."
        )

    # Lấy dữ liệu theo batch
    src_cur.execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(table_name)))

    processed_count = 0
    inserted_count = 0
    skipped_fk_count = 0
    while True:
        rows = src_cur.fetchmany(batch_size)
        if not rows:
            break

        processed_count += len(rows)

        batch_rows = rows
        if article_id_idx is not None:
            batch_rows = [
                r for r in rows if r[article_id_idx] in existing_article_ids
            ]
            skipped_fk_count += len(rows) - len(batch_rows)

        if batch_rows:
            adapted_rows = [adapt_row(r) for r in batch_rows]
            dst_cur.executemany(insert_stmt, adapted_rows)
            dst_conn.commit()
            inserted_count += len(batch_rows)

        print(
            f"    Đã xử lý {processed_count} dòng của bảng {table_name} từ DB {source_db} "
            f"(chèn {inserted_count}, bỏ qua trùng/thiếu khóa {skipped_fk_count})"
        )

    src_cur.close()
    dst_cur.close()
    src_conn.close()
    dst_conn.close()

    print(
        f"[+] Xong bảng {table_name} từ {source_db}, tổng {processed_count} dòng "
        f"(đã chèn {inserted_count}, bỏ qua trùng/thiếu khóa {skipped_fk_count}).\n"
    )


def main():
    # Lấy list bảng từ DB đầu tiên, giả sử các DB còn lại giống schema
    print("[*] Đang lấy danh sách bảng từ DB đầu tiên...")
    tables = order_tables(get_public_tables(SOURCE_DATABASES[0]))
    print(f"    Tìm thấy {len(tables)} bảng: {tables}\n")

    # Lặp qua từng DB nguồn, từng bảng, rồi copy
    for db in SOURCE_DATABASES:
        print(f"========== ĐANG XỬ LÝ DB: {db} ==========")
        for table in tables:
            copy_table_data(db, TARGET_DATABASE, table)


if __name__ == "__main__":
    main()

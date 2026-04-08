# BA exported_data utilities

Repo này là tập hợp các script phục vụ workflow:

- Export dữ liệu crawler từ PostgreSQL ra CSV (articles / images / videos / categories…)
- Gộp dữ liệu từ nhiều database nguồn vào `news_db`
- Download ảnh/video theo manifest CSV
- Export/tiền xử lý ảnh theo nhóm category (law/politics/society)
- Một số script “one-off” để dọn dữ liệu / thống kê

> Lưu ý: nhiều script đang dùng **đường dẫn hard-code** (vd: `/mnt/drive2`, `/data/...`, port DB khác nhau). README mô tả theo hiện trạng; bạn thường cần chỉnh hằng số trong file `.py` hoặc truyền tham số CLI (nếu script có hỗ trợ).

## Cấu trúc thư mục

```
.
├─ csv_files/                  # snapshot CSV lớn (đang .gitignore)
├─ output_of_scripts/          # log/output tạm (đang .gitignore)
├─ scripts/                    # script bảo trì/tiện ích
├─ get_images/                 # export ảnh theo category + thêm local_path
├─ youtube-comment-downloader/ # tool tải comment YouTube (đang .gitignore)
├─ exported_data.py
├─ exported_data_by_date.py
├─ merged_db.py
├─ merged_csv.py
├─ download_image.py
├─ download_image_v2.py
├─ download_video.py
├─ download_video_m3u8_vtv.py
├─ download_video_m3u8_vietnamplus.py
└─ download_youtube_videos.py
```

### `csv_files/` (dữ liệu CSV)

Mỗi nguồn thường có 3 file:

- `articles.csv`
- `article_images.csv` (có thể có thêm `article_images_with_status.csv`)
- `article_videos.csv`

Ví dụ: `csv_files/lastest_news/`.

## Yêu cầu môi trường

- Python 3.x
- Các thư viện thường dùng: `pandas`, `psycopg2`, `aiohttp`, `tqdm`, `requests`
- Tải video m3u8: cần `ffmpeg` trong PATH (hoặc truyền `--ffmpeg-path`)
- Tải video YouTube: cần `yt-dlp` trong PATH (hoặc truyền `--yt-dlp`)
- PostgreSQL local (một số script dùng `localhost:5432`, một số dùng `localhost:15432`)

## Workflow chính

### 1) Backup database (PostgreSQL)

File: `backup_db.py`

- Dùng `pg_dump` tạo file `.bak` vào `BACKUP_ROOT` (mặc định `/mnt/drive2/backup`)
- Cấu hình DB nằm ở đầu file: `DB_NAMES`, `PG_HOST`, `PG_PORT`, `PG_USER`

Chạy:

```
python backup_db.py
```

### 2) Export PostgreSQL → CSV

#### Export toàn bộ table

File: `exported_data.py`

- `DB_NAMES` mặc định: `["lastest_news"]`
- Kết nối: `postgresql://crawl:crawl@localhost:15432/<db>`
- Output: `/data/BA_workspace/exported_data/lastest_news_<timestamp>/<db>/*.csv`

Chạy:

```
python exported_data.py
```

#### Export theo khoảng ngày (lọc `publish_date`)

File: `exported_data_by_date.py`

- DB mặc định: `news_db` (`localhost:5432`)
- Chỉ export các bảng trong `TABLES_TO_EXPORT` (mặc định `["articles"]`)
- Khoảng ngày lấy từ `from_date`/`to_date` dạng `d_m_yy` (vd `14_3_26`)

Chạy:

```
python exported_data_by_date.py
```

### 3) Gộp nhiều DB nguồn → `news_db`

File: `merged_db.py`

- Sửa `SOURCE_DATABASES` để chọn DB nguồn cần copy
- DB đích: `TARGET_DATABASE = "news_db"`
- Copy theo thứ tự ưu tiên bảng: `categories` → `articles` → `article_images` → `article_videos`
- Insert có `ON CONFLICT DO NOTHING` để tránh trùng

Chạy:

```
python merged_db.py
```

## Download media

### 4) Download ảnh theo `article_images*.csv`

#### (Khuyên dùng) Async downloader + lọc theo `status`

File: `download_image_v2.py`

- Đọc `article_images_with_status.csv`
- Chỉ tải các dòng có `status` = `not_downloaded`
- Output theo cấu trúc:

```
<output_root>/<folder>/<article_id>_img_<sequence>.<ext>
```

CLI:

```
python download_image_v2.py --help
```

Ghi chú quan trọng:

- Script hiện lấy `base_dir` từ `DEFAULT_BASE_DIR` (không có flag), nên cần chỉnh `DEFAULT_BASE_DIR` để trỏ tới nơi chứa các folder CSV (vd `csv_files/`).
- Có thể dùng `--folders` để chỉ định subset folder.

#### Bản không có `status`

File: `download_image.py`

- Đọc `article_images.csv` (không lọc theo `status`)
- CLI tương tự `download_image_v2.py`

### 5) Download video

#### Download MP4 bằng cách parse HTML bài viết

File: `download_video.py`

CLI (có flag):

```
python download_video.py --help
```

Thường cần truyền đúng đường dẫn CSV vì mặc định trong file có thể không khớp layout của bạn:

- `--article-videos <.../article_videos.csv>`
- `--articles <.../articles.csv>`
- `--output-dir <folder lưu mp4>`

#### Download m3u8 → mp4 bằng FFmpeg (VTV / VietnamPlus)

Files:

- `download_video_m3u8_vtv.py`
- `download_video_m3u8_vietnamplus.py` (hỗ trợ cả link `.mp4`/`.m3u8` và có header `Referer`)

CLI:

```
python download_video_m3u8_vtv.py --help
python download_video_m3u8_vietnamplus.py --help
```

Yêu cầu:

- Có `ffmpeg` (hoặc truyền `--ffmpeg-path`)
- Có thể giới hạn song song bằng `--max-workers`

#### Download video YouTube bằng yt-dlp

File: `download_youtube_videos.py`

CLI:

```
python download_youtube_videos.py --help
```

## Export ảnh theo nhóm category (law/politics/society)

Thư mục: `get_images/`

### 1) Lấy danh sách category từ DB

File: `get_images/get_categories.py`

- Đọc `DATABASE_URL` từ `get_images/.env`
- Tạo/cập nhật các file:
  - `get_images/categories_law.txt`
  - `get_images/categories_politics.txt`
  - `get_images/categories_society.txt`

Chạy:

```
python get_images/get_categories.py
```

### 2) Export `article_images` + category ra CSV theo nhóm

File: `get_images/export_specific_category_images.py`

- Export ra `/mnt/drive2/{laws,politics,society}/article_images_<group>_00001.csv` (chunk theo `MAX_ROWS_PER_FILE`)

Chạy:

```
python get_images/export_specific_category_images.py
```

### 3) Thêm cột `local_path` trỏ tới ảnh đã tải về

File: `get_images/add_local_path.py`

- Scan `BAOANH_ROOT = /mnt/drive2/baoanh_crawler` để build index tên file → path
- Với danh sách `CSV_FILES` (hard-code), tạo file output `*_with_local.csv`

Chạy:

```
python get_images/add_local_path.py
```

## Script tiện ích (`scripts/`)

- `scripts/move_data.py`: move các folder có CSV từ `SOURCE_DIR` sang `DEST_DIR`
- `scripts/check_duplicate_img_urls.py`: so sánh 2 CSV và thống kê bản ghi trùng theo `(article_id, sequence)`
- `scripts/add_status_field_for_article_images_csv.py`: tạo `article_images_with_status.csv` bằng cách kiểm tra ảnh đã tồn tại trong `DOWNLOADED_DIR`
- `scripts/remove_thoi_bao_articles.py`: xóa bài viết (kèm ảnh/video cascade) trong `news_db` khớp với dữ liệu `thoibao` (cẩn thận!)
- `scripts/replace_sggp_articles.py`: tương tự cho `sggp` (cẩn thận!)

## YouTube comments

Thư mục `youtube-comment-downloader/` có README riêng: `youtube-comment-downloader/README.md`.

## Thống kê (report)

- `report_articles.py`: đếm số dòng `articles.csv` theo từng nguồn dưới `ROOT`
- `report_images.py`: đếm số file ảnh dưới `ROOT`

Các script này đang dùng `ROOT` hard-code; chỉnh trong file trước khi chạy.

import os
import subprocess
from datetime import datetime

# --- Cấu hình ---
DB_NAMES = ["lastest_news"]
# DB_NAMES = ["baohaiphong", "baocantho", "baothainguyen", "baocamau", "baodongkhoi", "baohatinh", "sggp",
# "anninhthudo", "vietbao", "nguoiquansat", "tinnhanhchungkhoan", "nhandan","giadinhsuckhoedoisong", 
# "daibieunhandan","congly", "kenh14", "vtv" , "nongnghiepmoitruong", 
# "cafebiz", "baodautu", "baolaocai", "vietnamplus" ,"cafef", "baoxaydung", "vneconomy", "baophapluat", "baodongnai", "bnews", "soha", "thoibao"]

BACKUP_ROOT = "/mnt/drive2/backup"  # Thư mục gốc lưu backup
PG_USER = "crawl"
PG_HOST = "localhost"
PG_PORT = "15432"

# --- Tạo thư mục gốc backup ---
os.makedirs(BACKUP_ROOT, exist_ok=True)

for DB_NAME in DB_NAMES:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = os.path.join(BACKUP_ROOT, f"{DB_NAME}_{timestamp}.bak")

    print(f"📦 Backing up database: {DB_NAME} → {backup_file}")

    try:
        # Dùng pg_dump để tạo file backup nhị phân
        subprocess.run(
            [
                "pg_dump",
                "-h", PG_HOST,
                "-p", PG_PORT,
                "-U", PG_USER,
                "-F", "c",        # định dạng custom (.bak)
                "-b",             # bao gồm large objects
                "-v",             # verbose
                "-f", backup_file,
                DB_NAME,
            ],
            check=True,
            env={"PGPASSWORD": "crawl"}  # tránh hỏi password
        )

        print(f"✅ Backup completed: {backup_file}\n")

    except subprocess.CalledProcessError as e:
        print(f"❌ Error while backing up {DB_NAME}: {e}")

print("🎉 All PostgreSQL backups finished.")

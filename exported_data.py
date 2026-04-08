import os
import pandas as pd
import psycopg2
from datetime import datetime
# DB_NAMES = ["baohaiphong", "baocantho", "baothainguyen", "baocamau", "baodongkhoi", "baohatinh", "sggp",\
#  "anninhthudo", "vietbao", "nguoiquansat", "tinnhanhchungkhoan", "nhandan","giadinhsuckhoedoisong", \
# "daibieunhandan","congly", "kenh14", "vtv" , "nongnghiepmoitruong", \
# "cafebiz", "baodautu", "baolaocai", "vietnamplus" ,"cafef", "baoxaydung", "vneconomy", "baophapluat", "baodongnai", "bnews", "soha", "thoibao"]
DB_NAMES = ["lastest_news"]
# OUTPUT_BASE = "/mnt/drive4/crawler_data"
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT_BASE = f"/data/BA_workspace/exported_data/lastest_news_{timestamp}"

for DB_NAME in DB_NAMES:
    DB_URL = f"postgresql://crawl:crawl@localhost:15432/{DB_NAME}"
    OUTPUT_DIR = f"{OUTPUT_BASE}/{DB_NAME}"
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    conn = psycopg2.connect(DB_URL)
    cur = conn.cursor()

    # Get all table names
    cur.execute("SELECT tablename FROM pg_tables WHERE schemaname='public';")
    tables = [row[0] for row in cur.fetchall()]

    for table in tables:
        print(f"Exporting {table}...")
        df = pd.read_sql_query(f'SELECT * FROM "{table}"', conn)
        df.to_csv(f"{OUTPUT_DIR}/{table}.csv", index=False)

    cur.close()
conn.close()
print("✅ Export complete.")

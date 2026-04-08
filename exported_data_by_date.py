import os
import pandas as pd
import psycopg2
from datetime import date, datetime, timedelta

DB_NAMES = ["news_db"]
# timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
from_date = "14_3_26"
to_date="7_4_26"
OUTPUT_BASE = f"/data/BA_workspace/exported_data/news_db_{from_date}_to_{to_date}"
TABLES_TO_EXPORT = ["articles"]

def _parse_d_m_yy_underscored(value: str) -> date:
    parts = value.split("_")
    if len(parts) != 3:
        raise ValueError(f"Invalid date format: {value!r}. Expected d_m_yy, e.g. 14_3_26")
    day, month, year_2 = (int(parts[0]), int(parts[1]), int(parts[2]))
    if year_2 < 0 or year_2 > 99:
        raise ValueError(f"Invalid 2-digit year in: {value!r}")
    return date(2000 + year_2, month, day)


for DB_NAME in DB_NAMES:
    DB_URL = f"postgresql://crawl:crawl@localhost:5432/{DB_NAME}"
    OUTPUT_DIR = f"{OUTPUT_BASE}/{DB_NAME}"
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    conn = psycopg2.connect(DB_URL)
    start_date = _parse_d_m_yy_underscored(from_date)
    end_date_inclusive = _parse_d_m_yy_underscored(to_date)
    start_ts = datetime.combine(start_date, datetime.min.time())
    end_ts_exclusive = datetime.combine(end_date_inclusive + timedelta(days=1), datetime.min.time())

    for table in TABLES_TO_EXPORT:
        print(f"Exporting {table}...")
        out_path = f"{OUTPUT_DIR}/{table}.csv"
        df = pd.read_sql_query(
            f'SELECT * FROM "{table}" WHERE publish_date >= %s AND publish_date < %s',
            conn,
            params=(start_ts, end_ts_exclusive),
        )
        df.to_csv(out_path, index=False)

    conn.close()
print("✅ Export complete.")

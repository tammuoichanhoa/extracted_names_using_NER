# Bóc Tách Tên Người từ Bài Báo (Vietnamese NER)

## Mô Tả Dự Án

Công cụ này sử dụng mô hình Named Entity Recognition (NER) Pre-trained của Việt Nam để **bóc tách (trích xuất) tên người từ các bài báo điện tử**, bao gồm:
- Tên đầy đủ
- Tên riêng
- Tên viết tắt
- Các biến thể khác nhau

Kết quả được lưu vào file CSV với cấu trúc: `article_id | list_names` (danh sách tên JSON).

**Mô hình sử dụng:** `NlpHUST/ner-vietnamese-electra-base` - một mô hình ELECTRA được huấn luyện trên dữ liệu tiếng Việt.

---

## Tính Năng Chính

✅ **Xử lý Batch:** Chạy NER trên nhiều đoạn văn bản cùng lúc để tối ưu hóa hiệu suất  
✅ **Hỗ trợ GPU:** Tự động phát hiện và sử dụng GPU nếu có sẵn  
✅ **Tiếp tục xử lý:** Nếu bị gián đoạn, có thể tiếp tục từ nơi dừng lại (resume)  
✅ **Khử trùng lặp:** Tự động loại bỏ các tên trùng nhau trong một bài báo  
✅ **Xử lý văn bản dài:** Chia nhỏ bài báo thành các đoạn (~180 từ) để không vượt quá giới hạn của mô hình  
✅ **Chuẩn hóa văn bản:** Xóa dấu, chuẩn hóa khoảng trắng, xử lý ký tự đặc biệt  
✅ **CLI linh hoạt:** Hỗ trợ xử lý một hoặc nhiều file CSV nhập vào

---

## Yêu Cầu Môi Trường

- **Python:** 3.9 hoặc cao hơn (khuyến nghị 3.10+)
- **GPU (tùy chọn):** CUDA 11.8+ để tăng tốc độ xử lý
- **RAM:** ≥8GB (16GB+ được khuyến nghị cho các file lớn)

---

## Cài Đặt

### 1. Clone hoặc tải mã nguồn
```bash
git clone https://github.com/tammuoichanhoa/extracted_names_using_NER.git
```

### 2. Tạo Virtual Environment
```bash
python3 -m venv .venv
source .venv/bin/activate  # Trên macOS/Linux
# hoặc: .venv\Scripts\activate  # Trên Windows
```

### 3. Cài Đặt Dependencies
```bash
pip install --upgrade pip
pip install torch transformers safetensors
```

Nếu dùng GPU (CUDA):
```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```

---

## Cấu Trúc Đầu Vào (Input CSV)

File CSV đầu vào phải có các cột:
- **id** (bắt buộc): ID duy nhất của bài báo
- **title**: Tiêu đề bài báo
- **description**: Mô tả ngắn
- **content**: Nội dung bài báo

Ví dụ:
```csv
id,title,description,content
1,"Tổng bí thư Nguyễn Phú Trọng qua đời","Tổng bí thư qua đời vào ngày 19/7/2024","Sáng nay, tại Hà Nội, Tổng bí thư Nguyễn Phú Trọng đã qua đời ở tuổi 80..."
2,"Phó Thủ tướng Vũ Đức Đam làm việc tại Bộ Y tế","Phó Thủ tướng Vũ Đức Đam đánh giá công tác phòng chống dịch","Chiều hôm nay, Phó Thủ tướng Vũ Đức Đam đã có buổi làm việc với Bộ Y tế..."
```

---

## Cấu Trúc Đầu Ra (Output CSV)

```csv
article_id,list_names
1,"[""Nguyễn Phú Trọng""]"
2,"[""Vũ Đức Đam""]"
```

Trong đó:
- **article_id**: ID bài báo gốc
- **list_names**: Danh sách tên người được trích xuất (định dạng JSON array)

---

## Cách Sử Dụng

### Chế độ 1: Xử lý Một File

```bash
python main.py \
  --input /path/to/articles.csv \
  --output /path/to/output.csv
```

Hoặc sử dụng giá trị mặc định:
```bash
python main.py
```

**Giá trị mặc định:**
- Input: `articles.csv`
- Output: `extracted_person_names_14_3_26_to_7_4_26.csv`

### Chế độ 2: Xử lý Nhiều File

```bash
python main.py \
  --inputs /path/to/file1.csv /path/to/file2.csv /path/to/file3.csv \
  --output-dir /path/to/output_folder
```

**Chi tiết:**
- Với mỗi file input, output sẽ được tạo với tên: `{parent_dir}_{file_stem}_extracted_person_names.csv`
- Nếu không chỉ định `--output-dir`, kết quả sẽ được lưu cùng thư mục với file input

### Chế độ 3: Kiểm Tra Nhanh (Giới Hạn Số Bài)

```bash
python main.py \
  --input /path/to/articles.csv \
  --output /path/to/output.csv \
  --max-articles 100
```

Chỉ xử lý 100 bài báo đầu tiên để kiểm tra.

### Thay Đổi Batch Size (Tùy Chọn)

```bash
python main.py \
  --input /path/to/articles.csv \
  --output /path/to/output.csv \
  --batch-size 64
```

**Giá trị mặc định:** `128`  
**Khuyến nghị:**
- GPU: 128-256
- CPU: 16-32

---

## Tham Số Dòng Lệnh

| Tham số | Loại | Mặc định | Mô Tả |
|--------|------|---------|-------|
| `--input` | Path | `/data/BA_workspace/exported_data/news_db_14_3_26_to_7_4_26/news_db/articles.csv` | Đường dẫn file CSV đầu vào (chế độ một file) |
| `--output` | Path | `/data/BA_workspace/extract_name_using_NER/lastest_news/extracted_person_names_14_3_26_to_7_4_26.csv` | Đường dẫn file CSV đầu ra (chế độ một file) |
| `--inputs` | Path[] | - | Danh sách file CSV đầu vào (chế độ nhiều file) |
| `--output-dir` | Path | - | Thư mục lưu kết quả khi xử lý nhiều file |
| `--batch-size` | int | 128 | Số đoạn văn bản xử lý trong một lần |
| `--max-articles` | int | - | Giới hạn số bài báo cần xử lý (tùy chọn) |

---

## Quy Trình Xử Lý Chi Tiết

```
1. ĐỌC CSV
   ↓
2. VỚI MỖI BÀI BÁO:
   ├─ Ghép: title + description + content
   ├─ Chuẩn hóa: khoảng trắng, ký tự đặc biệt
   ├─ CHIA THÀNH ĐOẠN (~180 từ mỗi đoạn)
   │
3. XỬ LÝ BATCH:
   ├─ Gửi các đoạn đến NER pipeline
   ├─ Lấy entity nhóm PER (PERSON)
   ├─ Làm sạch: xóa "##", dấu câu
   │
4. KHỬ TRÙNG VÀ CHUẨN HÓA:
   ├─ Tạo khóa chuẩn hóa: lowercase + xóa dấu
   ├─ Loại bỏ tên trùng trong một bài
   │
5. LƯU KẾT QUẢ:
   ├─ Ghi vào CSV: article_id + danh sách tên (JSON)
   └─ Hiển thị tiến độ / hoàn thành
```

---

## Ví Dụ Thực Tế

### Ví dụ 1: Xử lý một file đơn giản
```bash
python main.py --input articles.csv --output result.csv
```

### Ví dụ 2: Xử lý nhiều file từ các nguồn tin khác nhau
```bash
python main.py \
  --inputs \
    /data/BA_workspace/exported_data/dantri/articles.csv \
    /data/BA_workspace/exported_data/vnexpress/articles.csv \
    /data/BA_workspace/exported_data/thoibao/articles.csv \
  --output-dir /data/BA_workspace/extract_name_using_NER/lastest_news/
```

### Ví dụ 3: Kiểm tra nhanh
```bash
python main.py \
  --input /data/BA_workspace/exported_data/news_db_14_3_26_to_7_4_26/news_db/articles.csv \
  --output test_output.csv \
  --max-articles 50
```

### Ví dụ 4: Tối ưu cho CPU yếu
```bash
python main.py \
  --input articles.csv \
  --output result.csv \
  --batch-size 16
```

---

## Tiếp Tục Xử Lý (Resume)

Nếu quá trình bị gián đoạn (Ctrl+C, lỗi mạng, v.v.), bạn có thể chạy lại cùng lệnh:

```bash
python main.py --input articles.csv --output result.csv
```

**Cách hoạt động:**
1. Script kiểm tra file output có tồn tại hay không
2. Nếu có, nó đọc các `article_id` đã xử lý
3. Bỏ qua những bài đã xử lý, tiếp tục từ bài tiếp theo
4. Ghi thêm hàng mới vào cuối file đầu ra

**Lưu ý:** Đảm bảo không xóa file output nếu muốn tiếp tục.

---

## Hiểu Về Output

### Cấu Trúc JSON của `list_names`

Mỗi bài báo có một danh sách tên được lưu dưới dạng JSON array:

```json
["Nguyễn Phú Trọng", "Vũ Đức Đam", "Phạm Minh Chính"]
```

### Xử Lý Output trong Python

```python
import csv
import json

with open('output.csv', 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        article_id = row['article_id']
        names = json.loads(row['list_names'])  # Chuyển từ JSON string thành list
        print(f"Article {article_id}: {names}")
```

### Xử Lý Output trong Pandas

```python
import pandas as pd
import json

df = pd.read_csv('output.csv')
df['list_names'] = df['list_names'].apply(json.loads)  # Parse JSON
print(df.head())
```

---

## Thống Kê Kết Quả

Script `stat.py` giúp đếm số lượng bản ghi trong các file output:

```bash
python stat.py
```

**Kết quả:** File `record_stats.txt` chứa thống kê số lượng bài báo xử lý được trong mỗi file.

---

## Khắc Phục Sự Cố

### ❌ Lỗi: "CUDA out of memory"
**Giải pháp:** Giảm batch size
```bash
python main.py --input articles.csv --output result.csv --batch-size 32
```

### ❌ Lỗi: "Model not found" hoặc "Connection error"
**Giải pháp:** Mô hình sẽ được tải lần đầu từ Hugging Face. Đảm bảo internet ổn định.

Để download mô hình trước:
```python
from transformers import AutoModelForTokenClassification, AutoTokenizer

MODEL_NAME = "NlpHUST/ner-vietnamese-electra-base"
tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
model = AutoModelForTokenClassification.from_pretrained(MODEL_NAME)
```

### ❌ Lỗi: "CSV field size limit exceeded"
**Giải pháp:** Script đã được cấu hình để xử lý các trường CSV rất lớn (10M ký tự). Nếu vẫn gặp lỗi, hãy kiểm tra tính toàn vẹn của file CSV.

### ❌ Lỗi: "No articles found in CSV"
**Giải pháp:** Kiểm tra:
- File CSV có tồn tại và có dữ liệu không?
- Có cột `id`, `title`, `description`, `content` không?
- Encoding của file có phải UTF-8 không?

---

## Hiệu Suất & Thời Gian Chạy

**Ước tính thời gian xử lý:**

| Liên Hệ | Số Bài | GPU (RTX 3080) | CPU (i7-12700) | Ghi Chú |
|---------|--------|----------------|----------------|---------|
| Nhanh | 100 | ~30s | ~2 phút | File nhỏ |
| Bình | 10,000 | ~3-5 phút | ~20-30 phút | File vừa |
| Lâu | 100,000 | ~30-50 phút | ~3-5 giờ | File lớn |

**Tối ưu hóa:**
- Để tăng tốc độ trên CPU: giảm batch size nhưng tăng số luồng (nếu có thể)
- Sử dụng GPU nếu có sẵn - nhanh hơn 5-10 lần
- Phân chia file lớn thành nhiều file nhỏ và xử lý song song

---

## Cấu Trúc Thư Mục

```
extract_name_using_NER/
├── README.md                    # Tài liệu này
├── main.py                      # Script chính
├── stat.py                      # Script đếm thống kê
├── plan.md                      # Kế hoạch dự án
├── record_stats.txt             # Output của stat.py
├── .venv/                       # Virtual environment
├── .git/                        # Git repository
├── data/                        # Thư mục dữ liệu input (tùy chọn)
└── lastest_news/                # Thư mục output mặc định
    └── extracted_person_names_14_3_26_to_7_4_26.csv
```

---

## Ghi Chú Kỹ Thuật

### Mô hình được sử dụng
- **Tên:** `NlpHUST/ner-vietnamese-electra-base`
- **Kiến trúc:** ELECTRA (Efficiently Learning an Encoder that Classifies Token Replacements Accurately)
- **Huấn luyện:** Trên dữ liệu tiếng Việt
- **Nhóm entity hỗ trợ:** PER (Person), LOC (Location), ORG (Organization)
- **Max length:** 512 token (tương đương ~400-500 từ)

### Các bước xử lý văn bản
1. **Chuẩn hóa khoảng trắng:** `\s+` → ` ` (một space)
2. **Xóa dấu:** Phân tích NFD để loại bỏ diacritics
3. **Làm sạch entity:** Loại bỏ `##` (subword marker), dấu câu bám
4. **Khử trùng:** Dùng khóa `lowercase + no_accents` để so sánh

### Aggregation Strategy
Sử dụng `aggregation_strategy="simple"` để nhóm các token liên tiếp thành entity.

---

## Tài Liệu Liên Quan

- **Hugging Face Hub:** https://huggingface.co/NlpHUST/ner-vietnamese-electra-base
- **Transformers Library:** https://huggingface.co/docs/transformers/
- **PyTorch:** https://pytorch.org/
- **Encoding UTF-8:** Đảm bảo tất cả CSV sử dụng UTF-8 encoding

---

## Licese & Tác Giả

- **Mô hình NER:** NlpHUST (Trường Đại học Bách Khoa - Đại học Quốc gia Hà Nội)
- **Script xử lý:** [Your Name/Organization]

---

## Hỗ Trợ & Đóng Góp

Nếu gặp vấn đề hoặc có ý kiến đóng góp, vui lòng:
1. Kiểm tra lại cấu hình input/output
2. Xem phần "Khắc Phục Sự Cố" trên
3. Kiểm tra các tham số dòng lệnh có chính xác không

---

**Cập nhật lần cuối:** April 8, 2026

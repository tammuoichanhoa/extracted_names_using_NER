Mục tiêu: Bóc tách tên người (tên đầy đủ, tên riêng, tên viết tắt) từ các bài báo trong `data/thoibao/articles.csv` bằng mô hình `NlpHUST/ner-vietnamese-electra-base`, xuất bảng `id, article_id, extracted_person_name` ra file CSV.

Kế hoạch:
1) Chuẩn bị môi trường: tạo env Python (ưu tiên 3.10/3.11 để có sẵn wheel), cài `torch`, `transformers`, `safetensors`, `pandas` (hoặc `csv`), thiết lập HF cache.
2) Tiền xử lý: đọc từng bản ghi từ CSV, ghép `title + description + content`, chuẩn hóa xuống một chuỗi, tách văn bản thành các đoạn ~180-200 từ để không vượt quá max length của mô hình.
3) Nhận dạng thực thể: nạp pipeline NER với `aggregation_strategy="simple"`, chạy theo batch (8-16 đoạn/lượt) để tận dụng vector hóa CPU, chỉ giữ entity nhóm PER.
4) Hậu xử lý tên: chuẩn hóa khoảng trắng/ký tự, loại dấu câu bám, sinh biến thể (đầy đủ, tên riêng = token cuối, viết tắt = chữ cái đầu viết hoa, dạng liền & có dấu chấm), khử trùng lặp theo article_id bằng khóa không dấu/không phân biệt hoa thường.
5) Xuất kết quả: với mỗi tên duy nhất của bài, tạo `id` tuần tự, ghi `article_id` gốc và `extracted_person_name` ra file CSV trong thư mục `data/thoibao/` (hoặc `output/`), log tiến trình để dễ kiểm tra.

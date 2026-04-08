import os
from pathlib import Path

ROOT = Path("/mnt/drive2/baoanh_crawler")

# Các đuôi ảnh cần đếm
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

def count_images_in_folder(folder: Path):
    """Đếm số ảnh trong 1 thư mục (bao gồm cả subfolder nếu có)."""
    count = 0
    for root, dirs, files in os.walk(folder):
        for f in files:
            if Path(f).suffix.lower() in IMAGE_EXT:
                count += 1
    return count


def main():
    total = 0
    folder_counts = {}

    # duyệt từng thư mục con
    for item in ROOT.iterdir():
        if item.is_dir():
            num = count_images_in_folder(item)
            folder_counts[item.name] = num
            total += num

    # ---- IN KẾT QUẢ ----
    print("SỐ ẢNH TRONG MỖI THƯ MỤC CON:")
    for name, num in sorted(folder_counts.items(), key=lambda x: x[0]):
        print(f"{name:25} : {num}")

    print("\nTỔNG SỐ ẢNH TRONG TOÀN BỘ:", total)


if __name__ == "__main__":
    main()

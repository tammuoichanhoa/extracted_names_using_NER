from __future__ import annotations

import argparse
import csv
import json
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

try:
    # Preferred new-style OpenAI client (`pip install openai>=1.0.0`)
    from openai import OpenAI  # type: ignore[import-not-found]

    _HAS_OPENAI_CLIENT = True
except Exception:  # pragma: no cover - optional dependency
    OpenAI = None  # type: ignore[assignment]
    _HAS_OPENAI_CLIENT = False


DEFAULT_INPUT = Path("data/thoibao/articles.csv")
DEFAULT_OUTPUT = Path("data/thoibao/labels_llm.csv")
DEFAULT_MODEL = "gpt-4.1-mini"
DEFAULT_TPM_LIMIT = 80000  # soft limit client-side, dưới ngưỡng 100k TPM trong thông báo lỗi

# Để tránh prompt quá dài, chỉ lấy tối đa N ký tự đầu nội dung.
MAX_CONTENT_CHARS = 8000


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\xa0", " ")).strip()


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def normalize_key(name: str) -> str:
    return normalize_whitespace(strip_accents(name)).lower()


def build_article_text(row: Dict[str, str]) -> str:
    parts = [row.get("title", ""), row.get("description", ""), row.get("content", "")]
    text = normalize_whitespace(" \n ".join(p for p in parts if p))
    if len(text) > MAX_CONTENT_CHARS:
        return text[:MAX_CONTENT_CHARS]
    return text


def iter_articles(path: Path) -> Iterable[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            yield row


def to_label_string(names: Sequence[str]) -> str:
    cleaned: List[str] = []
    seen: set[str] = set()
    for name in names:
        name = normalize_whitespace(name)
        if not name:
            continue
        key = normalize_key(name)
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(name)
    if not cleaned:
        return "[]"
    return "[" + "; ".join(cleaned) + "]"


def parse_name_list(raw: str) -> List[str]:
    raw = (raw or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("[")
        end = raw.rfind("]")
        if start != -1 and end != -1 and start < end:
            try:
                data = json.loads(raw[start : end + 1])
            except json.JSONDecodeError:
                return []
        else:
            return []

    if not isinstance(data, list):
        return []

    names: List[str] = []
    for item in data:
        if isinstance(item, str):
            item = item.strip()
            if item:
                names.append(item)
    return names


@dataclass
class LLMConfig:
    model: str = DEFAULT_MODEL
    # Soft limit tokens per minute để tránh vượt quá quota của tài khoản.
    # Nếu None thì không giới hạn phía client.
    tpm_limit: int | None = None


class TokenRateLimiter:
    """Giới hạn token/phút ở phía client để giảm rủi ro bị 429.

    Cách làm rất đơn giản, mang tính ước lượng:
    - Ước lượng số token dựa trên độ dài chuỗi (chars).
    - Cộng dồn trong cửa sổ 60s; nếu vượt quá tpm_limit thì sleep cho tới khi đủ quota.
    """

    def __init__(self, tpm_limit: int | None = None) -> None:
        self.tpm_limit = tpm_limit
        self._events: list[tuple[float, int]] = []

    def estimate_tokens(self, system_prompt: str, user_prompt: str) -> int:
        if self.tpm_limit is None:
            return 0
        text = f"{system_prompt}\n{user_prompt}"
        # Rất an toàn: giả định ~1 token / 2 ký tự, nhân hệ số để cộng thêm phần completion.
        base = max(256, len(text) // 2)
        return int(base * 1.5)

    def acquire(self, tokens: int) -> None:
        if self.tpm_limit is None or tokens <= 0:
            return

        while True:
            now = time.time()
            window_start = now - 60.0
            # Loại bỏ các record đã quá 60s
            self._events = [(t, tok) for (t, tok) in self._events if t >= window_start]
            used = sum(tok for _, tok in self._events)

            if used + tokens <= self.tpm_limit:
                self._events.append((now, tokens))
                return

            # Còn vượt, chờ tới khi sự kiện cũ nhất ra khỏi cửa sổ 60s
            oldest_time = min(t for t, _ in self._events)
            sleep_for = (oldest_time + 60.0) - now
            if sleep_for <= 0:
                # Nếu vì lý do nào đó sleep_for âm/0 thì vòng lặp sẽ tiếp tục
                continue
            print(f"[rate-limit] Đang chờ {sleep_for:.1f}s để không vượt quá tpm_limit={self.tpm_limit}")
            time.sleep(sleep_for)


class LLMLabeler:
    def __init__(self, config: LLMConfig) -> None:
        if not _HAS_OPENAI_CLIENT:
            raise RuntimeError(
                "Thư viện `openai` chưa được cài hoặc không dùng client mới.\n"
                "Cài đặt bằng: pip install --upgrade openai\n"
                "Sau đó cấu hình API key qua biến môi trường OPENAI_API_KEY."
            )
        self._client = OpenAI()
        self._config = config
        self._rate_limiter = TokenRateLimiter(tpm_limit=config.tpm_limit)

    def label_article(self, article_id: str, title: str, description: str, content: str) -> List[str]:
        """Gọi LLM để chọn các nhân vật chính của bài báo.

        - Không lấy tên tác giả (thường ở cuối bài: 'Trà My – Thoibao.de', 'Hồng Lĩnh', 'Thu Phương', ...).
        - Chỉ lấy tên người (không lấy cơ quan, địa danh, tổ chức).
        - Ưu tiên 1–3 nhân vật chính mà bài báo xoay quanh; có thể trả về [] nếu không có.
        - Output LLM PHẢI là JSON list các chuỗi.
        """
        system_prompt = (
            "Bạn là chuyên gia tiếng Việt, nhiệm vụ là gán NHÃN NGƯỜI CHÍNH cho bài báo.\n"
            "Với mỗi bài, hãy xác định tối đa 3 nhân vật chính (có thể 0) mà nội dung xoay quanh.\n"
            "Yêu cầu:\n"
            "- Chỉ liệt kê tên người (cá nhân cụ thể), không liệt kê tổ chức, cơ quan, quốc gia.\n"
            "- Không liệt kê tên tác giả xuất hiện ở cuối bài sau dấu gạch ngang, ví dụ: 'Trà My – Thoibao.de', "
            "'Hồng Lĩnh', 'Thu Phương', ...\n"
            "- Nếu người đó có nhiều cách gọi (ví dụ: 'Thủ tướng Phạm Minh Chính', 'ông Chính'), "
            "hãy chọn 1 cách viết ngắn gọn, dễ hiểu, có thể là tên đầy đủ hoặc biệt danh quen dùng.\n"
            "- Nếu không có nhân vật đáng kể, trả về danh sách rỗng.\n"
            "Định dạng trả lời: chỉ trả về JSON list các chuỗi, ví dụ:\n"
            "  [\"Nguyễn Đức Trung\", \"Thủ Chính\"]\n"
            "KHÔNG giải thích thêm, KHÔNG thêm text ngoài JSON."
        )

        article_text = build_article_text(
            {
                "title": title,
                "description": description,
                "content": content,
            }
        )

        user_prompt = (
            f"ID bài báo: {article_id}\n\n"
            f"Tiêu đề: {title or '(trống)'}\n\n"
            f"Mô tả: {description or '(trống)'}\n\n"
            "Nội dung:\n"
            f"{article_text}\n\n"
            "Hãy trả về JSON list các tên người chính mà bài báo xoay quanh."
        )

        # Tự throttle bằng cách ước lượng token trước khi gọi API.
        est_tokens = self._rate_limiter.estimate_tokens(system_prompt, user_prompt)
        self._rate_limiter.acquire(est_tokens)

        response = self._client.chat.completions.create(
            model=self._config.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
        )
        raw = response.choices[0].message.content or ""
        names = parse_name_list(raw)
        return names


def write_output(path: Path, rows: Sequence[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["article_id", "list_names"])
        writer.writeheader()
        writer.writerows(rows)


def run(
    input_path: Path = DEFAULT_INPUT,
    output_path: Path = DEFAULT_OUTPUT,
    model: str = DEFAULT_MODEL,
    max_articles: int | None = None,
    tpm_limit: int | None = None,
) -> None:
    start_time = time.time()

    labeler = LLMLabeler(LLMConfig(model=model, tpm_limit=tpm_limit))

    output_path.parent.mkdir(parents=True, exist_ok=True)

    processed_article_ids: set[str] = set()
    existing_rows = 0
    if output_path.exists():
        with output_path.open("r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                article_id = row.get("article_id")
                if article_id:
                    processed_article_ids.add(article_id)
                    existing_rows += 1
        file_mode = "a"
        write_header = False
        if existing_rows:
            print(f"[info] found existing output with {existing_rows} rows; will append new labels")
    else:
        file_mode = "w"
        write_header = True

    new_rows = 0
    with output_path.open(file_mode, newline="", encoding="utf-8") as f_out:
        writer = csv.DictWriter(f_out, fieldnames=["article_id", "list_names"])
        if write_header:
            writer.writeheader()

        for idx, row in enumerate(iter_articles(input_path), start=1):
            if max_articles is not None and idx > max_articles:
                break

            article_id = row.get("id") or str(idx)
            if article_id in processed_article_ids:
                continue

            title = row.get("title") or ""
            description = row.get("description") or ""
            content = row.get("content") or ""

            print(f"[info] labeling article {idx} (id={article_id})...")
            try:
                names = labeler.label_article(article_id, title, description, content)
            except Exception as exc:  # pragma: no cover - runtime/network errors
                print(f"[warn] LLM call failed for article {article_id}: {exc}")
                names = []

            writer.writerow(
                {
                    "article_id": article_id,
                    "list_names": to_label_string(names),
                }
            )
            f_out.flush()
            new_rows += 1

    elapsed = time.time() - start_time
    total_rows = existing_rows + new_rows
    print(f"[done] wrote {new_rows} new rows (total {total_rows}) to {output_path} in {elapsed:.2f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=(
            "Sinh nhãn tên người chính cho các bài trong articles.csv bằng LLM "
            "(ví dụ OpenAI GPT-4.1-mini)."
        )
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Path tới input articles.csv")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Path tới file CSV nhãn output (mặc định: data/thoibao/labels_llm.csv)",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=DEFAULT_MODEL,
        help="Tên model LLM, ví dụ: gpt-4.1, gpt-4.1-mini, gpt-4o-mini, ...",
    )
    parser.add_argument(
        "--max-articles",
        type=int,
        default=None,
        help="Giới hạn số bài để chạy thử (mặc định: tất cả).",
    )
    parser.add_argument(
        "--tpm-limit",
        type=int,
        default=DEFAULT_TPM_LIMIT,
        help=(
            "Soft limit tokens/phút ở phía client để tự throttle, "
            "giúp tránh bị rate_limit_exceeded (mặc định: 80000). "
            "Đặt None hoặc 0 để tắt."
        ),
    )
    args = parser.parse_args()
    run(
        input_path=args.input,
        output_path=args.output,
        model=args.model,
        max_articles=args.max_articles,
        tpm_limit=args.tpm_limit if args.tpm_limit and args.tpm_limit > 0 else None,
    )

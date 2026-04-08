from __future__ import annotations

import argparse
import csv
import json
import re
import time
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline


MODEL_NAME = "NlpHUST/ner-vietnamese-electra-base"
DEFAULT_INPUT = Path("/data/BA_workspace/exported_data/news_db_14_3_26_to_7_4_26/news_db/articles.csv")
DEFAULT_OUTPUT = Path("/data/BA_workspace/extract_name_using_NER/lastest_news/extracted_person_names_14_3_26_to_7_4_26.csv")
BATCH_SIZE = 128
CHUNK_WORDS = 180

# Allow very long CSV fields (e.g. full article content)
csv.field_size_limit(10_000_000)


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\xa0", " ")).strip()


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def normalize_key(name: str) -> str:
    return normalize_whitespace(strip_accents(name)).lower()


def clean_entity_text(text: str) -> str:
    cleaned = normalize_whitespace(text.replace("##", ""))
    return cleaned.strip(".,;:!?\"'“”‘’()[]{}<>…-–—")


def generate_name_variants(name: str) -> List[str]:
    # Only return the cleaned entity text; do not create additional variants.
    cleaned = clean_entity_text(name)
    if len(cleaned) < 2:
        return []
    return [cleaned]


def chunk_text(text: str, max_words: int = CHUNK_WORDS) -> Iterable[str]:
    words = text.split()
    for i in range(0, len(words), max_words):
        yield " ".join(words[i : i + max_words])


def iter_articles(path: Path) -> Iterable[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            yield row


def collect_person_entities(predictions: Sequence[Dict[str, str]]) -> List[str]:
    names = []
    for ent in predictions:
        group = ent.get("entity_group") or ent.get("entity") or ""
        group_upper = group.upper()
        if group_upper == "PER" or group_upper.endswith("PER") or "PERSON" in group_upper:
            names.append(ent.get("word", ""))
    return names


def build_article_text(row: Dict[str, str]) -> str:
    parts = [row.get("title", ""), row.get("description", ""), row.get("content", "")]
    return normalize_whitespace(" \n ".join(p for p in parts if p))


def write_output(path: Path, rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["article_id", "list_names"])
        writer.writeheader()
        writer.writerows(rows)


def build_ner_pipeline():
    # Lazily choose device: GPU if available, otherwise CPU.
    try:
        import torch

        device = 0 if torch.cuda.is_available() else -1
    except Exception:  # pragma: no cover - torch optional
        device = -1

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForTokenClassification.from_pretrained(MODEL_NAME)
    max_length = getattr(model.config, "max_position_embeddings", 512) or 512
    tokenizer.model_max_length = max_length
    return pipeline(
        "token-classification",
        model=model,
        tokenizer=tokenizer,
        aggregation_strategy="simple",
        device=device,
    )


def _run_with_ner(
    ner,
    input_path: Path,
    output_path: Path,
    batch_size: int = BATCH_SIZE,
    max_articles: int | None = None,
) -> None:
    start_time = time.time()

    # If an output file already exists, treat it as a partial run and resume:
    #   - load existing article_ids so we can skip them
    #   - count names so progress logging remains meaningful
    processed_article_ids: set[str] = set()
    total_names = 0
    existing_rows = 0
    if output_path.exists():
        with output_path.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                article_id = row.get("article_id")
                if not article_id:
                    continue
                processed_article_ids.add(article_id)
                existing_rows += 1
                try:
                    names = json.loads(row.get("list_names") or "[]")
                except json.JSONDecodeError:
                    names = []
                if isinstance(names, list):
                    total_names += len(names)

        if existing_rows:
            print(
                f"[resume] found {existing_rows} existing rows in {output_path}; "
                "skipping those article_ids and appending new ones"
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        write_header = output_path.stat().st_size == 0
    else:
        write_header = True

    # In-memory accumulators for current in-flight articles, keyed by article_id.
    article_name_keys: Dict[str, set[str]] = defaultdict(set)
    article_names: Dict[str, List[str]] = defaultdict(list)

    # Global batch across multiple articles for better throughput.
    batch_texts: List[str] = []
    batch_meta: List[tuple[str, bool]] = []  # (article_id, is_last_chunk_for_article)

    rows_written = 0

    def flush_batch() -> None:
        nonlocal batch_texts, batch_meta, total_names, rows_written
        if not batch_texts:
            return

        outputs = ner(batch_texts, batch_size=batch_size)
        # Process predictions and, whenever we see the last chunk for an article,
        # immediately write that article's row to disk.
        for ents, (article_id, is_last_chunk) in zip(outputs, batch_meta):
            for raw_name in collect_person_entities(ents):
                for variant in generate_name_variants(raw_name):
                    key = normalize_key(variant)
                    if key in article_name_keys[article_id]:
                        continue
                    article_name_keys[article_id].add(key)
                    article_names[article_id].append(variant)
                    total_names += 1

            if is_last_chunk:
                names_for_article = article_names.pop(article_id, [])
                article_name_keys.pop(article_id, None)
                if names_for_article:
                    writer.writerow(
                        {
                            "article_id": article_id,
                            "list_names": json.dumps(names_for_article, ensure_ascii=False),
                        }
                    )
                    out_f.flush()
                    rows_written += 1

                    if rows_written and rows_written % 200 == 0:
                        print(
                            f"[info] processed {rows_written + existing_rows} articles; "
                            f"collected {total_names} unique names"
                        )

        batch_texts, batch_meta = [], []

    with output_path.open("a", newline="", encoding="utf-8") as out_f:
        writer = csv.DictWriter(out_f, fieldnames=["article_id", "list_names"])
        if write_header:
            writer.writeheader()

        for idx, row in enumerate(iter_articles(input_path), start=1):
            if max_articles is not None and idx > max_articles:
                break

            article_id = row.get("id") or str(idx)

            # When resuming, skip any article_id that is already present in the output CSV.
            if article_id in processed_article_ids:
                continue

            text = build_article_text(row)
            if not text:
                continue

            chunks = [chunk for chunk in chunk_text(text) if chunk]
            if not chunks:
                continue

            num_chunks = len(chunks)
            for i, chunk in enumerate(chunks):
                if not chunk:
                    continue
                is_last_chunk = i == num_chunks - 1
                batch_texts.append(chunk)
                batch_meta.append((article_id, is_last_chunk))
                if len(batch_texts) >= batch_size:
                    flush_batch()

        # Process any remaining chunks.
        flush_batch()

    elapsed = time.time() - start_time
    print(f"[done] wrote {rows_written + existing_rows} rows ({total_names} unique names) to {output_path} in {elapsed:.2f}s")


def run(
    input_path: Path = DEFAULT_INPUT,
    output_path: Path = DEFAULT_OUTPUT,
    batch_size: int = BATCH_SIZE,
    max_articles: int | None = None,
) -> None:
    ner = build_ner_pipeline()
    _run_with_ner(
        ner=ner,
        input_path=input_path,
        output_path=output_path,
        batch_size=batch_size,
        max_articles=max_articles,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extract person names from Thoibao articles using VN NER.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Path to input articles.csv")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Path to output CSV")
    parser.add_argument(
        "--inputs",
        type=Path,
        nargs="+",
        help="Optional: multiple input CSV files. If provided, --input/--output are ignored.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Optional: directory for output files when using --inputs. Default: same directory as each input file.",
    )
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE, help="NER batch size")
    parser.add_argument(
        "--max-articles", type=int, default=None, help="Optionally limit number of articles for quick checks"
    )
    args = parser.parse_args()

    if args.inputs:
        ner = build_ner_pipeline()
        if args.output_dir:
            args.output_dir.mkdir(parents=True, exist_ok=True)

        for in_path in args.inputs:
            parent = in_path.parent.name  # ví dụ: anninhthudo
            stem = in_path.stem           # ví dụ: articles
            out_name = f"{parent}_{stem}_extracted_person_names.csv"

            if args.output_dir:
                out_path = args.output_dir / out_name
            else:
                out_path = in_path.with_name(out_name)

            print(f"[info] running NER for {in_path} -> {out_path}")

            _run_with_ner(
                ner=ner,
                input_path=in_path,
                output_path=out_path,
                batch_size=args.batch_size,
                max_articles=args.max_articles,
            )
    else:
        run(
            input_path=args.input,
            output_path=args.output,
            batch_size=args.batch_size,
            max_articles=args.max_articles,
        )

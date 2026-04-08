from pathlib import Path

import pandas as pd


def merge_articles(base_dir: Path) -> None:
    new_articles_path = base_dir / "articles.csv"
    old_articles_path = base_dir /"vnexpress" / "articles_merged.csv"
    output_path = base_dir / "final" / "articles.csv"

    new_articles_df = pd.read_csv(new_articles_path)
    old_articles_df = pd.read_csv(old_articles_path)

    # Combine rows from both CSVs
    merged_df = pd.concat([new_articles_df, old_articles_df], ignore_index=True)

    # Remove duplicate records based on the same URL, keeping only one
    merged_df = merged_df.drop_duplicates(subset=["url"])

    merged_df.to_csv(output_path, index=False)
    print(f"✅ Merged articles CSV written to: {output_path}")


def merge_article_images(base_dir: Path) -> None:
    new_images_path = base_dir / "article_images.csv"
    old_images_path = base_dir /"vnexpress" / "article_images_merged.csv"
    output_path = base_dir /"final" / "article_images.csv"

    new_images_df = pd.read_csv(new_images_path)
    old_images_df = pd.read_csv(old_images_path)

    # Combine rows from both CSVs
    merged_df = pd.concat([new_images_df, old_images_df], ignore_index=True)

    # Remove exact duplicate rows, keeping only one
    merged_df = merged_df.drop_duplicates()

    merged_df.to_csv(output_path, index=False)
    print(f"✅ Merged article_images CSV written to: {output_path}")


def merge_article_videos(base_dir: Path) -> None:
    new_videos_path = base_dir / "article_videos.csv"
    old_videos_path = base_dir /"vnexpress" / "article_videos_merged.csv"
    output_path = base_dir / "final" / "article_videos.csv"

    new_videos_df = pd.read_csv(new_videos_path)
    old_videos_df = pd.read_csv(old_videos_path)

    # Combine rows from both CSVs
    merged_df = pd.concat([new_videos_df, old_videos_df], ignore_index=True)

    # Remove exact duplicate rows, keeping only one
    merged_df = merged_df.drop_duplicates()

    merged_df.to_csv(output_path, index=False)
    print(f"✅ Merged article_videos CSV written to: {output_path}")


def main() -> None:
    base_dir = Path(__file__).resolve().parent / "vnexpress" 

    merge_articles(base_dir)
    merge_article_images(base_dir)
    merge_article_videos(base_dir)


if __name__ == "__main__":
    main()

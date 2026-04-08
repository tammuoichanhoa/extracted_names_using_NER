from pathlib import Path
import shutil


SOURCE_DIR = Path("/home/dev/BA_workspace/exported_data")
DEST_DIR = Path("/mnt/drive2/baoanh_crawler/baoanh_crawler_text")
EXCLUDED_FOLDERS = {"ba_xuly"}


def folder_contains_csv(folder: Path) -> bool:
    """
    Return True when the directory contains at least one CSV file anywhere under it.
    """
    return any(folder.rglob("*.csv"))


def copy_directory_without_metadata(source: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)

    destination.mkdir(parents=True, exist_ok=True)

    for path in source.rglob("*"):
        target_path = destination / path.relative_to(source)
        if path.is_dir():
            target_path.mkdir(parents=True, exist_ok=True)
        else:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target_path)

    shutil.rmtree(source)


def move_directory(source: Path, destination: Path) -> None:
    try:
        shutil.move(str(source), str(destination))
        return
    except (PermissionError, shutil.Error) as exc:
        print(f"Standard move failed for {source} -> {destination}: {exc}")
        print("Falling back to manual copy without metadata.")

    copy_directory_without_metadata(source, destination)


def move_folders_with_csv(source_dir: Path, destination_dir: Path) -> None:
    if not source_dir.exists():
        raise FileNotFoundError(f"Source directory not found: {source_dir}")

    destination_dir.mkdir(parents=True, exist_ok=True)

    for entry in source_dir.iterdir():
        if not entry.is_dir():
            continue

        if entry.name in EXCLUDED_FOLDERS:
            print(f"Skipping {entry} (folder excluded)")
            continue

        if not folder_contains_csv(entry):
            continue

        target_dir = destination_dir / entry.name
        if target_dir.exists():
            print(f"Skipping {entry} -> {target_dir} (destination already exists)")
            continue

        print(f"Moving {entry} -> {target_dir}")
        move_directory(entry, target_dir)


if __name__ == "__main__":
    move_folders_with_csv(SOURCE_DIR, DEST_DIR)

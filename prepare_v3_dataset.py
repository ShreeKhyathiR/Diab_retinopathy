from pathlib import Path
import random
import shutil

SOURCE_DIR = Path("v3_dataset")
OUTPUT_DIR = Path("v3_dataset_split")

TRAIN_RATIO = 0.80
SEED = 42

random.seed(SEED)

CLASS_MAPPING = {
    "Healthy": "No_DR",
    "Mild DR": "Mild",
    "Moderate DR": "Moderate",
    "Proliferate DR": "Proliferate_DR",
    "Severe DR": "Severe",
}

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}


def main():
    if not SOURCE_DIR.exists():
        print(f"ERROR: {SOURCE_DIR} not found.")
        return

    if OUTPUT_DIR.exists():
        print(f"ERROR: {OUTPUT_DIR} already exists.")
        print("Delete it only if you want to recreate the split.")
        return

    print("Preparing V3 dataset...")
    print()

    total_train = 0
    total_val = 0

    for source_class, target_class in CLASS_MAPPING.items():

        source_folder = SOURCE_DIR / source_class

        if not source_folder.exists():
            print(f"ERROR: Missing folder: {source_folder}")
            return

        images = [
            p for p in source_folder.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        ]

        random.shuffle(images)

        split_index = int(len(images) * TRAIN_RATIO)

        train_images = images[:split_index]
        val_images = images[split_index:]

        train_folder = OUTPUT_DIR / "train" / target_class
        val_folder = OUTPUT_DIR / "val" / target_class

        train_folder.mkdir(parents=True, exist_ok=True)
        val_folder.mkdir(parents=True, exist_ok=True)

        for image in train_images:
            shutil.copy2(image, train_folder / image.name)

        for image in val_images:
            shutil.copy2(image, val_folder / image.name)

        total_train += len(train_images)
        total_val += len(val_images)

        print(
            f"{source_class:18} -> "
            f"Train: {len(train_images):4} | "
            f"Validation: {len(val_images):4}"
        )

    print()
    print("=" * 55)
    print(f"Total training images:   {total_train}")
    print(f"Total validation images: {total_val}")
    print(f"Total images:            {total_train + total_val}")
    print("=" * 55)
    print()
    print("V3 dataset preparation completed successfully.")


if __name__ == "__main__":
    main()
    
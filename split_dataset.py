from pathlib import Path
import shutil
from sklearn.model_selection import train_test_split

# Original dataset
SOURCE = Path("dataset")

# New folders
TRAIN = Path("dataset_split/train")
VAL = Path("dataset_split/val")
TEST = Path("dataset_split/test")

CLASSES = [
    "No_DR",
    "Mild",
    "Moderate",
    "Severe",
    "Proliferate_DR"
]

# Create output folders
for class_name in CLASSES:
    (TRAIN / class_name).mkdir(parents=True, exist_ok=True)
    (VAL / class_name).mkdir(parents=True, exist_ok=True)
    (TEST / class_name).mkdir(parents=True, exist_ok=True)

print("\nSTARTING DATASET SPLIT")
print("=" * 50)

total = 0

for class_name in CLASSES:

    # Find the class folder anywhere inside dataset/
    folders = list(SOURCE.rglob(class_name))

    if not folders:
        print(f"{class_name}: FOLDER NOT FOUND")
        continue

    source_folder = folders[0]

    images = [
        file for file in source_folder.iterdir()
        if file.suffix.lower() in [".jpg", ".jpeg", ".png"]
    ]

    # First split: 70% train, 30% temporary
    train_images, temp_images = train_test_split(
        images,
        test_size=0.30,
        random_state=42
    )

    # Second split: temporary into 15% validation and 15% test
    val_images, test_images = train_test_split(
        temp_images,
        test_size=0.50,
        random_state=42
    )

    # Copy images
    for image in train_images:
        shutil.copy2(image, TRAIN / class_name / image.name)

    for image in val_images:
        shutil.copy2(image, VAL / class_name / image.name)

    for image in test_images:
        shutil.copy2(image, TEST / class_name / image.name)

    print(
        f"{class_name:18} "
        f"Train: {len(train_images):4} | "
        f"Val: {len(val_images):4} | "
        f"Test: {len(test_images):4}"
    )

    total += len(images)

print("=" * 50)
print(f"TOTAL IMAGES SPLIT: {total}")
print("\nDataset splitting completed successfully!")
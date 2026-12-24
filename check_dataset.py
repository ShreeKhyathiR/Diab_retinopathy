from pathlib import Path

dataset_path = Path("dataset")

classes = [
    "No_DR",
    "Mild",
    "Moderate",
    "Severe",
    "Proliferate_DR"
]

print("\nDIABETIC RETINOPATHY DATASET CHECK")
print("=" * 45)

total = 0

for class_name in classes:
    folders = list(dataset_path.rglob(class_name))

    if not folders:
        print(f"{class_name:18} : FOLDER NOT FOUND")
        continue

    folder = folders[0]

    images = [
        file for file in folder.iterdir()
        if file.suffix.lower() in [".jpg", ".jpeg", ".png"]
    ]

    count = len(images)
    total += count

    print(f"{class_name:18} : {count} images")

print("=" * 45)
print(f"TOTAL IMAGES       : {total}")
print("=" * 45)
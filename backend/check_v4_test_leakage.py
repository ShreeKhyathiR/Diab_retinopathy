
from pathlib import Path
from collections import defaultdict
import hashlib

TEST_DIR = Path("dataset_split/test")

# These folders contain the additional dataset and its split.
# The raw folder is also checked, when present.
OTHER_DIRS = [
    Path("v3_dataset"),
    Path("v3_dataset_split/train"),
    Path("v3_dataset_split/val"),
]

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"
}


def image_files(folder):
    if not folder.is_dir():
        return []
    return [
        p for p in folder.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


if not TEST_DIR.is_dir():
    raise FileNotFoundError(f"APTOS test folder not found: {TEST_DIR}")

test_files = image_files(TEST_DIR)
other_files = []

for folder in OTHER_DIRS:
    if folder.is_dir():
        other_files.extend(image_files(folder))

print("APTOS test images:", len(test_files))
print("Additional dataset files checked:", len(other_files))

test_hashes = defaultdict(list)
for path in test_files:
    test_hashes[sha256(path)].append(path)

matches = []

for path in other_files:
    digest = sha256(path)
    if digest in test_hashes:
        for test_path in test_hashes[digest]:
            matches.append((test_path, path))

print("\nExact duplicate matches:", len(matches))

for test_path, other_path in matches[:50]:
    print("\nAPTOS test:", test_path)
    print("Other file:", other_path)

if not matches:
    print(
        "\nNo exact byte-for-byte duplicates found. "
        "This does not rule out resized, recompressed, or near-duplicate images."
    )
else:
    print(
        "\nWARNING: exact matches were found. Review them before trusting "
        "the V4 evaluation."
    )

from pathlib import Path
import csv
import math

from PIL import Image, ImageDraw, ImageFont

CSV_PATH = Path("dr_model/original_vs_v4_predictions.csv")
OUTPUT_PATH = Path("dr_model/v4_introduced_errors_contact_sheet.jpg")

with CSV_PATH.open("r", newline="", encoding="utf-8-sig") as f:
    rows = [
        row for row in csv.DictReader(f)
        if row["outcome"] == "v4_introduced_error"
    ]

if not rows:
    raise SystemExit("No V4-introduced errors found in the CSV.")

thumb_w, thumb_h = 280, 235
label_h = 105
columns = 4
rows_count = math.ceil(len(rows) / columns)

sheet = Image.new(
    "RGB",
    (columns * thumb_w, rows_count * (thumb_h + label_h)),
    "white",
)
draw = ImageDraw.Draw(sheet)

try:
    font = ImageFont.truetype("arial.ttf", 15)
    small_font = ImageFont.truetype("arial.ttf", 13)
except OSError:
    font = ImageFont.load_default()
    small_font = ImageFont.load_default()

for index, row in enumerate(rows):
    image_path = Path(row["image"])
    if not image_path.is_file():
        print("Missing image:", image_path)
        continue

    image = Image.open(image_path).convert("RGB")
    image.thumbnail((thumb_w - 12, thumb_h - 12))

    x = (index % columns) * thumb_w
    y = (index // columns) * (thumb_h + label_h)

    image_x = x + (thumb_w - image.width) // 2
    image_y = y + (thumb_h - image.height) // 2
    sheet.paste(image, (image_x, image_y))

    text_y = y + thumb_h + 4
    labels = [
        f"Actual: {row['actual']}",
        f"Original: {row['original_prediction']} ({row['original_confidence_percent']}%)",
        f"V4: {row['v4_prediction']} ({row['v4_confidence_percent']}%)",
        image_path.name,
    ]

    for line_no, text in enumerate(labels):
        draw.text(
            (x + 6, text_y + line_no * 21),
            text,
            fill="black",
            font=font if line_no < 3 else small_font,
        )

sheet.save(OUTPUT_PATH, quality=92)
print("Contact sheet saved to:", OUTPUT_PATH)
print("Images included:", len(rows))

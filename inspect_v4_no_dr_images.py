from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

names = [
    "7fdb177b8f7d.png",
    "af6a1508cd95.png",
    "d74ccc796517.png",
    "d911dd40c63b.png",
]

base = Path("dataset_split/test/No_DR")
output = Path("dr_model/v4_no_dr_error_comparison.jpg")

cell_w, image_h, label_h = 500, 450, 100
sheet = Image.new("RGB", (cell_w * 2, (image_h + label_h) * 2), "white")
draw = ImageDraw.Draw(sheet)

try:
    font = ImageFont.truetype("arial.ttf", 17)
except OSError:
    font = ImageFont.load_default()

for i, name in enumerate(names):
    path = base / name
    if not path.exists():
        print("Missing:", path)
        continue

    image = Image.open(path).convert("RGB")
    image.thumbnail((cell_w - 20, image_h - 20))

    x = (i % 2) * cell_w
    y = (i // 2) * (image_h + label_h)

    sheet.paste(
        image,
        (x + (cell_w - image.width) // 2,
         y + (image_h - image.height) // 2)
    )

    draw.text((x + 8, y + image_h + 5),
              f"Reference label: No_DR | {name}",
              fill="black", font=font)

sheet.save(output, quality=95)
print("Saved:", output)

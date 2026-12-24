
from pathlib import Path
import sys

import torch
from torch import nn
from torchvision import models, transforms
from PIL import Image

MODEL_PATH = Path("dr_model/dr_model_v4.pth")
CLASSES = ["Mild", "Moderate", "No_DR", "Proliferate_DR", "Severe"]
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

if len(sys.argv) != 2:
    print('Usage: python predict_dr_v4_test.py "path\\to\\retinal_image.png"')
    raise SystemExit(1)

IMAGE_PATH = Path(sys.argv[1])

if not MODEL_PATH.is_file():
    raise FileNotFoundError(f"V4 model not found: {MODEL_PATH}")

if not IMAGE_PATH.is_file():
    raise FileNotFoundError(f"Image not found: {IMAGE_PATH}")

transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])

try:
    checkpoint = torch.load(
        MODEL_PATH,
        map_location=DEVICE,
        weights_only=True,
    )
except TypeError:
    checkpoint = torch.load(MODEL_PATH, map_location=DEVICE)

if checkpoint.get("class_names") != CLASSES:
    raise RuntimeError(
        f"Unexpected V4 class order: {checkpoint.get('class_names')}"
    )

model = models.resnet18(weights=None)
model.fc = nn.Linear(model.fc.in_features, len(CLASSES))
model.load_state_dict(checkpoint["model_state_dict"])
model.to(DEVICE)
model.eval()

with Image.open(IMAGE_PATH) as image:
    image = image.convert("RGB")
    tensor = transform(image).unsqueeze(0).to(DEVICE)

with torch.no_grad():
    logits = model(tensor)
    probabilities = torch.softmax(logits, dim=1)[0]

predicted_index = int(probabilities.argmax().item())

print("\nV4 EXPERIMENTAL PREDICTION")
print("Image:", IMAGE_PATH)
print("Predicted class:", CLASSES[predicted_index])
print(f"Model confidence: {probabilities[predicted_index].item() * 100:.2f}%")
print("\nClass probabilities:")

for index, class_name in enumerate(CLASSES):
    print(f"{class_name:18}: {probabilities[index].item() * 100:.2f}%")

print("\nExperimental output only; not a medical diagnosis.")

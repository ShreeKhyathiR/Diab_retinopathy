from pathlib import Path

import torch
import torch.nn as nn
from torchvision import transforms, models
from PIL import Image


# ============================================================
# V3 MODEL TEST SCRIPT
# This file only tests dr_model_v3.pth.
# It does NOT modify the existing website/model.
# ============================================================

MODEL_PATH = Path("dr_model") / "dr_model_v3.pth"

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


# ------------------------------------------------------------
# Load model
# ------------------------------------------------------------

checkpoint = torch.load(
    MODEL_PATH,
    map_location=DEVICE
)

class_names = checkpoint["class_names"]
image_size = checkpoint["image_size"]

model = models.resnet18(weights=None)

model.fc = nn.Linear(
    model.fc.in_features,
    len(class_names)
)

model.load_state_dict(
    checkpoint["model_state_dict"]
)

model = model.to(DEVICE)
model.eval()


# ------------------------------------------------------------
# Image preprocessing
# ------------------------------------------------------------

transform = transforms.Compose([
    transforms.Resize((image_size, image_size)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])


# ------------------------------------------------------------
# Ask for image
# ------------------------------------------------------------

print("=" * 65)
print("V3 DIABETIC RETINOPATHY IMAGE TEST")
print("=" * 65)

image_path = input(
    "\nEnter the image path: "
).strip().strip('"')


# ------------------------------------------------------------
# Load image
# ------------------------------------------------------------

try:
    image = Image.open(image_path).convert("RGB")
except Exception as e:
    print("\nERROR: Could not open image.")
    print(e)
    raise SystemExit


# ------------------------------------------------------------
# Prediction
# ------------------------------------------------------------

image_tensor = transform(image).unsqueeze(0).to(DEVICE)

with torch.no_grad():
    output = model(image_tensor)

    probabilities = torch.softmax(output, dim=1)[0]

    predicted_index = torch.argmax(probabilities).item()

predicted_class = class_names[predicted_index]
confidence = probabilities[predicted_index].item() * 100


# ------------------------------------------------------------
# Display result
# ------------------------------------------------------------

print("\n" + "=" * 65)
print("RESULT")
print("=" * 65)

print(f"\nPredicted Stage : {predicted_class}")
print(f"Confidence      : {confidence:.2f}%")

print("\nAll class probabilities:")

for class_name, probability in zip(
    class_names,
    probabilities
):
    print(
        f"  {class_name:18s}: "
        f"{probability.item() * 100:.2f}%"
    )

print("\n" + "=" * 65)
print("V3 TEST COMPLETED")
print("=" * 65)
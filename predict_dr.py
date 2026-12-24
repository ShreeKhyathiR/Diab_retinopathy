from pathlib import Path

import torch
import torch.nn as nn
from torchvision import transforms, models
from PIL import Image


# ============================================================
# PATHS
# ============================================================

MODEL_PATH = Path("dr_model") / "dr_model.pth"

IMAGE_PATH = Path(
    r"C:\Users\Dell\OneDrive\Desktop\diabetes AI\dataset_split\test\Proliferate_DR\0318598cfd16.png"
)

# ============================================================
# DEVICE
# ============================================================

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

print()
print("=" * 60)
print("DIABETIC RETINOPATHY IMAGE PREDICTION")
print("=" * 60)
print()
print("Device:", DEVICE)


# ============================================================
# CHECK FILES
# ============================================================

if not MODEL_PATH.exists():
    print()
    print("ERROR: Model file not found.")
    print("Expected:", MODEL_PATH)
    raise SystemExit

if not IMAGE_PATH.exists():
    print()
    print("ERROR: Image file not found.")
    print("Expected:", IMAGE_PATH)
    raise SystemExit


# ============================================================
# LOAD MODEL CHECKPOINT
# ============================================================

print()
print("Loading trained model...")

checkpoint = torch.load(
    MODEL_PATH,
    map_location=DEVICE
)

class_names = checkpoint["class_names"]
image_size = checkpoint["image_size"]

print("Classes:", class_names)
print("Image size:", image_size)


# ============================================================
# CREATE SAME RESNET18 MODEL
# ============================================================

model = models.resnet18(weights=None)

model.fc = nn.Linear(
    model.fc.in_features,
    len(class_names)
)

model.load_state_dict(checkpoint["model_state_dict"])

model = model.to(DEVICE)
model.eval()


# ============================================================
# IMAGE TRANSFORMATION
# Same normalization used during validation/testing
# ============================================================

transform = transforms.Compose([
    transforms.Resize((image_size, image_size)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])


# ============================================================
# LOAD IMAGE
# ============================================================

print()
print("Loading image:")
print(IMAGE_PATH)

image = Image.open(IMAGE_PATH).convert("RGB")

image_tensor = transform(image)
image_tensor = image_tensor.unsqueeze(0)
image_tensor = image_tensor.to(DEVICE)


# ============================================================
# PREDICTION
# ============================================================

print()
print("Running prediction...")

with torch.no_grad():
    outputs = model(image_tensor)

    probabilities = torch.softmax(outputs, dim=1)

    predicted_index = torch.argmax(probabilities, dim=1).item()

    predicted_class = class_names[predicted_index]

    confidence = probabilities[0][predicted_index].item() * 100


# ============================================================
# DISPLAY RESULT
# ============================================================

print()
print("=" * 60)
print("PREDICTION RESULT")
print("=" * 60)

print()
print("Image:")
print(IMAGE_PATH.name)

print()
print("Predicted Class:")
print(predicted_class)

print()
print(f"Confidence: {confidence:.2f}%")

print()
print("ALL CLASS PROBABILITIES")
print("-" * 40)

for index, class_name in enumerate(class_names):
    probability = probabilities[0][index].item() * 100
    print(f"{class_name:18} : {probability:.2f}%")

print()
print("=" * 60)
print("PREDICTION COMPLETED")
print("=" * 60)
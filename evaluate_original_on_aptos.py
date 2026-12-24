from pathlib import Path
import json

import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
)

TEST_DIR = Path("dataset_split/test")
MODEL_PATH = Path("dr_model/dr_model.pth")
REPORT_PATH = Path("dr_model/original_aptos_evaluation.json")

CLASSES = ["Mild", "Moderate", "No_DR", "Proliferate_DR", "Severe"]
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

if not TEST_DIR.is_dir():
    raise FileNotFoundError(f"Test directory not found: {TEST_DIR}")
if not MODEL_PATH.is_file():
    raise FileNotFoundError(f"Original model not found: {MODEL_PATH}")

transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])

dataset = datasets.ImageFolder(str(TEST_DIR), transform=transform)

if dataset.classes != CLASSES:
    raise RuntimeError(
        f"Class mismatch. Expected {CLASSES}, found {dataset.classes}"
    )

loader = DataLoader(
    dataset,
    batch_size=16,
    shuffle=False,
    num_workers=0,
)

print("Loading original model:", MODEL_PATH)

try:
    checkpoint = torch.load(
        MODEL_PATH,
        map_location=DEVICE,
        weights_only=True,
    )
except TypeError:
    checkpoint = torch.load(MODEL_PATH, map_location=DEVICE)

if not isinstance(checkpoint, dict) or "model_state_dict" not in checkpoint:
    raise RuntimeError("Unexpected original model checkpoint format.")

if checkpoint.get("class_names") != CLASSES:
    raise RuntimeError(
        f"Checkpoint class order mismatch: {checkpoint.get('class_names')}"
    )

model = models.resnet18(weights=None)
model.fc = nn.Linear(model.fc.in_features, len(CLASSES))
model.load_state_dict(checkpoint["model_state_dict"])
model.to(DEVICE)
model.eval()

actual = []
predicted = []

print("Evaluating on", len(dataset), "APTOS test images...")

with torch.no_grad():
    for images, labels in loader:
        outputs = model(images.to(DEVICE))
        predictions = outputs.argmax(dim=1).cpu().tolist()
        predicted.extend(predictions)
        actual.extend(labels.tolist())

accuracy = accuracy_score(actual, predicted)
report = classification_report(
    actual,
    predicted,
    labels=list(range(len(CLASSES))),
    target_names=CLASSES,
    output_dict=True,
    zero_division=0,
)
matrix = confusion_matrix(
    actual,
    predicted,
    labels=list(range(len(CLASSES))),
)

print("\nORIGINAL MODEL RESULTS")
print(f"Accuracy: {accuracy * 100:.2f}%")
print(f"Macro F1: {report['macro avg']['f1-score'] * 100:.2f}%")
print(f"Weighted F1: {report['weighted avg']['f1-score'] * 100:.2f}%")

print("\nPer-class report:")
print(classification_report(
    actual,
    predicted,
    labels=list(range(len(CLASSES))),
    target_names=CLASSES,
    digits=4,
    zero_division=0,
))

print("\nConfusion matrix (rows = actual, columns = predicted):")
print("Class order:", CLASSES)
print(matrix)

results = {
    "model": str(MODEL_PATH),
    "test_dataset": str(TEST_DIR),
    "test_images": len(actual),
    "class_names": CLASSES,
    "accuracy": float(accuracy),
    "macro_f1": float(report["macro avg"]["f1-score"]),
    "weighted_f1": float(report["weighted avg"]["f1-score"]),
    "classification_report": report,
    "confusion_matrix": matrix.tolist(),
}

REPORT_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
print("\nReport saved to:", REPORT_PATH)
print("Original model and application code were not modified.")

from pathlib import Path
import csv
import json

import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

TEST_DIR = Path("dataset_split/test")
ORIGINAL_PATH = Path("dr_model/dr_model.pth")
V4_PATH = Path("dr_model/dr_model_v4.pth")
OUTPUT_CSV = Path("dr_model/original_vs_v4_predictions.csv")
OUTPUT_JSON = Path("dr_model/original_vs_v4_comparison.json")

CLASSES = ["Mild", "Moderate", "No_DR", "Proliferate_DR", "Severe"]
IMAGE_SIZE = 224
BATCH_SIZE = 16
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

if not TEST_DIR.is_dir():
    raise FileNotFoundError(f"Test directory not found: {TEST_DIR}")
for path in (ORIGINAL_PATH, V4_PATH):
    if not path.is_file():
        raise FileNotFoundError(f"Model not found: {path}")

transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])

dataset = datasets.ImageFolder(str(TEST_DIR), transform=transform)
if dataset.classes != CLASSES:
    raise RuntimeError(
        f"Class order mismatch. Expected {CLASSES}; found {dataset.classes}"
    )

loader = DataLoader(
    dataset, batch_size=BATCH_SIZE, shuffle=False, num_workers=0
)

def load_model(path):
    try:
        checkpoint = torch.load(
            path, map_location=DEVICE, weights_only=True
        )
    except TypeError:
        checkpoint = torch.load(path, map_location=DEVICE)

    if not isinstance(checkpoint, dict) or "model_state_dict" not in checkpoint:
        raise RuntimeError(f"Unexpected checkpoint format: {path}")

    if checkpoint.get("class_names") != CLASSES:
        raise RuntimeError(
            f"Class order mismatch in {path}: {checkpoint.get('class_names')}"
        )

    model = models.resnet18(weights=None)
    model.fc = nn.Linear(model.fc.in_features, len(CLASSES))
    model.load_state_dict(checkpoint["model_state_dict"])
    model.to(DEVICE)
    model.eval()
    return model

print("Device:", DEVICE)
print("Test images:", len(dataset))
print("Loading original model...")
original_model = load_model(ORIGINAL_PATH)
print("Loading V4 model...")
v4_model = load_model(V4_PATH)

rows = []
actual_all = []
original_all = []
v4_all = []

print("Evaluating both models on the same images...")
with torch.no_grad():
    for images, labels in loader:
        images = images.to(DEVICE)
        old_probs = torch.softmax(original_model(images), dim=1)
        new_probs = torch.softmax(v4_model(images), dim=1)

        old_conf, old_pred = old_probs.max(dim=1)
        new_conf, new_pred = new_probs.max(dim=1)

        for i, label in enumerate(labels.tolist()):
            actual_name = CLASSES[label]
            old_index = int(old_pred[i].item())
            new_index = int(new_pred[i].item())
            old_name = CLASSES[old_index]
            new_name = CLASSES[new_index]
            old_correct = old_index == label
            new_correct = new_index == label

            if old_correct and new_correct:
                outcome = "both_correct"
            elif not old_correct and not new_correct:
                outcome = "both_wrong"
            elif not old_correct and new_correct:
                outcome = "v4_fixed_original_error"
            else:
                outcome = "v4_introduced_error"

            rows.append({
                "image": str(Path(dataset.samples[len(rows)][0])),
                "actual": actual_name,
                "original_prediction": old_name,
                "original_confidence_percent": round(float(old_conf[i].item()) * 100, 2),
                "original_correct": old_correct,
                "v4_prediction": new_name,
                "v4_confidence_percent": round(float(new_conf[i].item()) * 100, 2),
                "v4_correct": new_correct,
                "outcome": outcome,
            })

            actual_all.append(label)
            original_all.append(old_index)
            v4_all.append(new_index)

def summarize(predictions):
    report = classification_report(
        actual_all, predictions, labels=list(range(len(CLASSES))),
        target_names=CLASSES, output_dict=True, zero_division=0
    )
    matrix = confusion_matrix(
        actual_all, predictions, labels=list(range(len(CLASSES)))
    )
    return {
        "accuracy": float(accuracy_score(actual_all, predictions)),
        "macro_f1": float(report["macro avg"]["f1-score"]),
        "weighted_f1": float(report["weighted avg"]["f1-score"]),
        "classification_report": report,
        "confusion_matrix": matrix.tolist(),
    }

original_summary = summarize(original_all)
v4_summary = summarize(v4_all)

counts = {}
for row in rows:
    counts[row["outcome"]] = counts.get(row["outcome"], 0) + 1

OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)

comparison = {
    "test_dataset": str(TEST_DIR),
    "test_images": len(dataset),
    "class_names": CLASSES,
    "original_model": str(ORIGINAL_PATH),
    "v4_model": str(V4_PATH),
    "original": original_summary,
    "v4": v4_summary,
    "prediction_outcome_counts": counts,
    "note": (
        "This is a development comparison on the existing APTOS test set, "
        "not an independent clinical validation."
    ),
}
OUTPUT_JSON.write_text(json.dumps(comparison, indent=2), encoding="utf-8")

print("\n=== FULL TEST-SET COMPARISON ===")
print(f"Images: {len(dataset)}")
print(f"Original accuracy: {original_summary['accuracy']:.2%}")
print(f"V4 accuracy:       {v4_summary['accuracy']:.2%}")
print(f"Original macro F1: {original_summary['macro_f1']:.2%}")
print(f"V4 macro F1:       {v4_summary['macro_f1']:.2%}")

print("\n=== PREDICTION OUTCOMES ===")
for name in [
    "both_correct", "v4_fixed_original_error",
    "v4_introduced_error", "both_wrong"
]:
    print(f"{name}: {counts.get(name, 0)}")

print("\n=== CLASS-WISE F1 ===")
for name in CLASSES:
    old_f1 = original_summary["classification_report"][name]["f1-score"]
    new_f1 = v4_summary["classification_report"][name]["f1-score"]
    print(
        f"{name:18} Original: {old_f1:.2%}  "
        f"V4: {new_f1:.2%}  Change: {new_f1-old_f1:+.2%}"
    )

print("\nSaved CSV:", OUTPUT_CSV)
print("Saved JSON:", OUTPUT_JSON)
print("No model checkpoints or application code were modified.")

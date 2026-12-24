
from pathlib import Path
import json
import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
)

# --------------------------------------------------
# Paths and settings
# --------------------------------------------------

TEST_DIR = Path("dataset_split/test")
MODEL_PATH = Path("dr_model/dr_model_v4.pth")
REPORT_PATH = Path("dr_model/v4_aptos_evaluation.json")

IMAGE_SIZE = 224
BATCH_SIZE = 16
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

EXPECTED_CLASSES = [
    "Mild",
    "Moderate",
    "No_DR",
    "Proliferate_DR",
    "Severe",
]

# --------------------------------------------------
# Verify files and test classes
# --------------------------------------------------

if not TEST_DIR.is_dir():
    raise FileNotFoundError(f"Test directory not found: {TEST_DIR}")

if not MODEL_PATH.is_file():
    raise FileNotFoundError(f"V4 model not found: {MODEL_PATH}")

transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])

test_dataset = datasets.ImageFolder(
    str(TEST_DIR),
    transform=transform,
)

print("Test classes:", test_dataset.classes)
print("Test images:", len(test_dataset))

if test_dataset.classes != EXPECTED_CLASSES:
    raise RuntimeError(
        "Test dataset class order does not match expected order.\n"
        f"Expected: {EXPECTED_CLASSES}\n"
        f"Found:    {test_dataset.classes}"
    )

test_loader = DataLoader(
    test_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0,
)

# --------------------------------------------------
# Load V4 checkpoint
# --------------------------------------------------

print("\nLoading V4 checkpoint...")
print("Device:", DEVICE)

# This checkpoint is a project-generated file.
# Load it only if it came from your own training run.
try:
    checkpoint = torch.load(
        MODEL_PATH,
        map_location=DEVICE,
        weights_only=True,
    )
except TypeError:
    # Compatibility fallback for older PyTorch versions.
    # Use only for your own trusted checkpoint.
    checkpoint = torch.load(
        MODEL_PATH,
        map_location=DEVICE,
    )

if not isinstance(checkpoint, dict):
    raise RuntimeError("Unexpected checkpoint format.")

if "model_state_dict" not in checkpoint:
    raise RuntimeError(
        "Checkpoint does not contain model_state_dict."
    )

checkpoint_classes = checkpoint.get("class_names")

if checkpoint_classes != EXPECTED_CLASSES:
    raise RuntimeError(
        "V4 checkpoint class order does not match test dataset.\n"
        f"Checkpoint: {checkpoint_classes}\n"
        f"Expected:   {EXPECTED_CLASSES}"
    )

model = models.resnet18(weights=None)
model.fc = nn.Linear(model.fc.in_features, len(EXPECTED_CLASSES))
model.load_state_dict(checkpoint["model_state_dict"])
model.to(DEVICE)
model.eval()

# --------------------------------------------------
# Evaluate
# --------------------------------------------------

all_labels = []
all_predictions = []

print("\nEvaluating V4 on the original APTOS test set...")

with torch.no_grad():
    for images, labels in test_loader:
        images = images.to(DEVICE)
        outputs = model(images)
        predictions = outputs.argmax(dim=1).cpu().numpy()

        all_predictions.extend(predictions.tolist())
        all_labels.extend(labels.numpy().tolist())

accuracy = accuracy_score(all_labels, all_predictions)

report = classification_report(
    all_labels,
    all_predictions,
    labels=list(range(len(EXPECTED_CLASSES))),
    target_names=EXPECTED_CLASSES,
    output_dict=True,
    zero_division=0,
)

matrix = confusion_matrix(
    all_labels,
    all_predictions,
    labels=list(range(len(EXPECTED_CLASSES))),
)

# --------------------------------------------------
# Display results
# --------------------------------------------------

print("\n" + "=" * 60)
print("V4 APTOS TEST RESULTS")
print("=" * 60)
print(f"Test images: {len(all_labels)}")
print(f"Accuracy: {accuracy * 100:.2f}%")
print(f"Macro F1: {report['macro avg']['f1-score'] * 100:.2f}%")
print(
    f"Weighted F1: "
    f"{report['weighted avg']['f1-score'] * 100:.2f}%"
)

print("\nPer-class report:")
print(
    classification_report(
        all_labels,
        all_predictions,
        labels=list(range(len(EXPECTED_CLASSES))),
        target_names=EXPECTED_CLASSES,
        zero_division=0,
        digits=4,
    )
)

print("Confusion matrix (rows = actual, columns = predicted):")
print("Class order:", EXPECTED_CLASSES)
print(matrix)

# --------------------------------------------------
# Save report to a new file
# --------------------------------------------------

results = {
    "model": str(MODEL_PATH),
    "test_dataset": str(TEST_DIR),
    "test_images": len(all_labels),
    "class_names": EXPECTED_CLASSES,
    "accuracy": float(accuracy),
    "macro_f1": float(report["macro avg"]["f1-score"]),
    "weighted_f1": float(report["weighted avg"]["f1-score"]),
    "classification_report": report,
    "confusion_matrix": matrix.tolist(),
}

REPORT_PATH.write_text(
    json.dumps(results, indent=2),
    encoding="utf-8",
)

print(f"\nEvaluation report saved to: {REPORT_PATH}")
print("No model or application files were modified.")

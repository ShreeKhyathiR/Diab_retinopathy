from pathlib import Path

import torch
import torch.nn as nn
from torchvision import datasets, transforms, models
from torch.utils.data import DataLoader
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix


# ============================================================
# PATHS
# ============================================================

TEST_DIR = Path("dataset_split") / "test"
MODEL_PATH = Path("dr_model") / "dr_model_v3.pth"

IMAGE_SIZE = 224
BATCH_SIZE = 16

DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)


# ============================================================
# TRANSFORM
# ============================================================

test_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])


# ============================================================
# LOAD TEST DATA
# ============================================================

test_dataset = datasets.ImageFolder(
    TEST_DIR,
    transform=test_transform
)

test_loader = DataLoader(
    test_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0
)

print("=" * 65)
print("V3 CROSS-DATASET TEST")
print("=" * 65)

print(f"Test dataset: {TEST_DIR}")
print(f"Test images:  {len(test_dataset)}")
print()

print("Classes:")

for i, name in enumerate(test_dataset.classes):
    print(f"  {i}: {name}")


# ============================================================
# LOAD V3 MODEL
# ============================================================

checkpoint = torch.load(
    MODEL_PATH,
    map_location=DEVICE
)

class_names = checkpoint["class_names"]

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


# ============================================================
# PREDICTION
# ============================================================

all_labels = []
all_predictions = []

with torch.no_grad():

    for images, labels in test_loader:

        images = images.to(DEVICE)

        outputs = model(images)

        predictions = torch.argmax(
            outputs,
            dim=1
        )

        all_labels.extend(
            labels.numpy()
        )

        all_predictions.extend(
            predictions.cpu().numpy()
        )


# ============================================================
# METRICS
# ============================================================

accuracy = accuracy_score(
    all_labels,
    all_predictions
)

macro_f1 = f1_score(
    all_labels,
    all_predictions,
    average="macro",
    zero_division=0
)

matrix = confusion_matrix(
    all_labels,
    all_predictions
)


# ============================================================
# RESULTS
# ============================================================

print()
print("=" * 65)
print("RESULTS")
print("=" * 65)

print(
    f"Accuracy:  {accuracy * 100:.2f}%"
)

print(
    f"Macro F1:  {macro_f1 * 100:.2f}%"
)

print()
print("Confusion Matrix:")
print()

print(
    "Rows = Actual | Columns = Predicted"
)

print()

print("              " + " ".join(
    f"{name[:10]:>10}"
    for name in class_names
))

for i, row in enumerate(matrix):

    print(
        f"{class_names[i][:10]:>10}  "
        + " ".join(
            f"{value:10}"
            for value in row
        )
    )


# ============================================================
# PER-CLASS F1
# ============================================================

per_class_f1 = f1_score(
    all_labels,
    all_predictions,
    average=None,
    zero_division=0
)

print()
print("Per-class F1:")

for name, score in zip(
    class_names,
    per_class_f1
):

    print(
        f"  {name:18}: {score * 100:.2f}%"
    )


print()
print("=" * 65)
print("V3 CROSS-DATASET TEST COMPLETED")
print("=" * 65)
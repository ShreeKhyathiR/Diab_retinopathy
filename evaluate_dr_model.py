from pathlib import Path
import torch
import torch.nn as nn
from torchvision import transforms, models, datasets
from torch.utils.data import DataLoader
from sklearn.metrics import confusion_matrix, classification_report
import numpy as np

DATA_DIR = Path("dataset_split")
MODEL_PATH = Path("dr_model") / "dr_model.pth"

IMAGE_SIZE = 224
BATCH_SIZE = 16

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

print()
print("=" * 70)
print("FULL DIABETIC RETINOPATHY TEST-SET EVALUATION")
print("=" * 70)
print("Device:", DEVICE)

checkpoint = torch.load(MODEL_PATH, map_location=DEVICE)

class_names = checkpoint["class_names"]
image_size = checkpoint.get("image_size", IMAGE_SIZE)

transform = transforms.Compose([
    transforms.Resize((image_size, image_size)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])

test_dir = DATA_DIR / "test"

test_dataset = datasets.ImageFolder(
    test_dir,
    transform=transform
)

test_loader = DataLoader(
    test_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False
)

print("Classes:", class_names)
print("Test images:", len(test_dataset))
print()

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

all_preds = []
all_targets = []

with torch.no_grad():

    for images, targets in test_loader:

        images = images.to(DEVICE)

        outputs = model(images)

        preds = torch.argmax(
            outputs,
            dim=1
        )

        all_preds.extend(
            preds.cpu().numpy()
        )

        all_targets.extend(
            targets.numpy()
        )

all_preds = np.array(all_preds)
all_targets = np.array(all_targets)

accuracy = (
    (all_preds == all_targets).mean()
    * 100
)

print("=" * 70)
print("OVERALL TEST RESULT")
print("=" * 70)

print(f"Test Accuracy: {accuracy:.2f}%")
print()

print("=" * 70)
print("CONFUSION MATRIX")
print("=" * 70)

cm = confusion_matrix(
    all_targets,
    all_preds,
    labels=list(range(len(class_names)))
)

print()
print("Rows    = Actual class")
print("Columns = Predicted class")
print()

print(
    f"{'Actual / Predicted':20}",
    end=""
)

for name in class_names:
    print(
        f"{name:18}",
        end=""
    )

print()

for i, name in enumerate(class_names):

    print(
        f"{name:20}",
        end=""
    )

    for j in range(len(class_names)):

        print(
            f"{cm[i, j]:18}",
            end=""
        )

    print()

print()

print("=" * 70)
print("PER-CLASS RESULTS")
print("=" * 70)

report = classification_report(
    all_targets,
    all_preds,
    labels=list(range(len(class_names))),
    target_names=class_names,
    digits=4,
    zero_division=0
)

print(report)

print("=" * 70)
print("IMPORTANT SEVERITY CONFUSIONS")
print("=" * 70)

name_to_idx = {
    name: i
    for i, name in enumerate(class_names)
}

def show_confusion(actual, predicted):

    if actual not in name_to_idx:
        return

    if predicted not in name_to_idx:
        return

    actual_index = name_to_idx[actual]
    predicted_index = name_to_idx[predicted]

    count = cm[
        actual_index,
        predicted_index
    ]

    total = cm[
        actual_index
    ].sum()

    percentage = (
        count / total * 100
        if total > 0
        else 0
    )

    print(
        f"{actual:18} -> "
        f"{predicted:18}: "
        f"{count:3} images "
        f"({percentage:.2f}%)"
    )


show_confusion("Mild", "Moderate")
show_confusion("Moderate", "Mild")
show_confusion("Moderate", "Severe")
show_confusion("Moderate", "Proliferate_DR")
show_confusion("Severe", "Moderate")
show_confusion("Severe", "Proliferate_DR")
show_confusion("Severe", "Mild")
show_confusion("Proliferate_DR", "Severe")
show_confusion("Proliferate_DR", "Moderate")

print()
print("=" * 70)
print("EVALUATION COMPLETED")
print("=" * 70)
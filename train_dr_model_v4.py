from pathlib import Path
from collections import Counter

import torch
import torch.nn as nn
from torch.utils.data import ConcatDataset, DataLoader, WeightedRandomSampler
from torchvision import datasets, transforms, models
from sklearn.metrics import f1_score, accuracy_score, confusion_matrix


# ============================================================
# V4 COMBINED DIABETIC RETINOPATHY MODEL
#
# Combines:
#   1. Original APTOS training dataset
#   2. New V3 training dataset
#
# Existing models are NOT modified.
#
# Output:
#   dr_model/dr_model_v4.pth
# ============================================================


# ------------------------------------------------------------
# Paths
# ------------------------------------------------------------

APTOS_TRAIN_DIR = Path("dataset_split") / "train"
APTOS_VAL_DIR = Path("dataset_split") / "val"

V3_TRAIN_DIR = Path("v3_dataset_split") / "train"
V3_VAL_DIR = Path("v3_dataset_split") / "val"

MODEL_DIR = Path("dr_model")
MODEL_PATH = MODEL_DIR / "dr_model_v4.pth"


# ------------------------------------------------------------
# Settings
# ------------------------------------------------------------

IMAGE_SIZE = 224
BATCH_SIZE = 16
NUM_EPOCHS = 15

LEARNING_RATE = 1e-4
WEIGHT_DECAY = 1e-4

PATIENCE = 5

DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)


# ------------------------------------------------------------
# Print information
# ------------------------------------------------------------

print("=" * 70)
print("V4 COMBINED DIABETIC RETINOPATHY MODEL")
print("=" * 70)

print(f"\nDevice: {DEVICE}")

print("\nDatasets:")
print(f"APTOS training : {APTOS_TRAIN_DIR}")
print(f"V3 training    : {V3_TRAIN_DIR}")

print(f"\nOutput model:")
print(MODEL_PATH)


# ------------------------------------------------------------
# Transforms
# ------------------------------------------------------------

train_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),

    transforms.RandomHorizontalFlip(p=0.5),

    transforms.RandomRotation(
        degrees=8
    ),

    transforms.RandomAffine(
        degrees=0,
        translate=(0.05, 0.05),
        scale=(0.95, 1.05)
    ),

    transforms.ColorJitter(
        brightness=0.10,
        contrast=0.10,
        saturation=0.05
    ),

    transforms.ToTensor(),

    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])


val_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),

    transforms.ToTensor(),

    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])


# ------------------------------------------------------------
# Load datasets
# ------------------------------------------------------------

aptos_train = datasets.ImageFolder(
    APTOS_TRAIN_DIR,
    transform=train_transform
)

v3_train = datasets.ImageFolder(
    V3_TRAIN_DIR,
    transform=train_transform
)

aptos_val = datasets.ImageFolder(
    APTOS_VAL_DIR,
    transform=val_transform
)

v3_val = datasets.ImageFolder(
    V3_VAL_DIR,
    transform=val_transform
)


# ------------------------------------------------------------
# Verify class order
# ------------------------------------------------------------

expected_classes = [
    "Mild",
    "Moderate",
    "No_DR",
    "Proliferate_DR",
    "Severe"
]

print("\nClasses:")

print("APTOS:", aptos_train.classes)
print("V3   :", v3_train.classes)

if aptos_train.classes != expected_classes:
    raise ValueError(
        f"Unexpected APTOS class order: {aptos_train.classes}"
    )

if v3_train.classes != expected_classes:
    raise ValueError(
        f"Unexpected V3 class order: {v3_train.classes}"
    )


class_names = expected_classes


# ------------------------------------------------------------
# Combine datasets
# ------------------------------------------------------------

combined_train = ConcatDataset([
    aptos_train,
    v3_train
])

combined_val = ConcatDataset([
    aptos_val,
    v3_val
])


print("\nDataset sizes:")

print(
    f"APTOS training images : {len(aptos_train)}"
)

print(
    f"V3 training images    : {len(v3_train)}"
)

print(
    f"Combined training     : {len(combined_train)}"
)

print(
    f"APTOS validation      : {len(aptos_val)}"
)

print(
    f"V3 validation         : {len(v3_val)}"
)

print(
    f"Combined validation   : {len(combined_val)}"
)


# ------------------------------------------------------------
# Calculate combined class distribution
# ------------------------------------------------------------

aptos_targets = [
    label for _, label in aptos_train.samples
]

v3_targets = [
    label for _, label in v3_train.samples
]

combined_targets = aptos_targets + v3_targets

class_counts = Counter(combined_targets)

print("\nCombined training distribution:")

for index, class_name in enumerate(class_names):

    print(
        f"{class_name:18s}: "
        f"{class_counts[index]}"
    )


# ------------------------------------------------------------
# Weighted sampler
#
# The new dataset is imbalanced, so we give minority classes
# somewhat more sampling probability.
# ------------------------------------------------------------

total_samples = len(combined_targets)
num_classes = len(class_names)

class_weights_sampler = {}

for class_index in range(num_classes):

    count = class_counts[class_index]

    class_weights_sampler[class_index] = (
        total_samples / (num_classes * count)
    )


sample_weights = [
    class_weights_sampler[label]
    for label in combined_targets
]


sampler = WeightedRandomSampler(
    weights=torch.DoubleTensor(sample_weights),
    num_samples=len(sample_weights),
    replacement=True
)


# ------------------------------------------------------------
# DataLoaders
# ------------------------------------------------------------

train_loader = DataLoader(
    combined_train,
    batch_size=BATCH_SIZE,
    sampler=sampler,
    num_workers=0
)

val_loader = DataLoader(
    combined_val,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0
)


# ------------------------------------------------------------
# Model
# ------------------------------------------------------------

print("\nLoading pretrained ResNet18...")

model = models.resnet18(
    weights=models.ResNet18_Weights.DEFAULT
)

model.fc = nn.Linear(
    model.fc.in_features,
    num_classes
)

model = model.to(DEVICE)


# ------------------------------------------------------------
# Loss
# ------------------------------------------------------------

# Mild class weighting instead of very aggressive weighting.
loss_weights = []

for class_index in range(num_classes):

    count = class_counts[class_index]

    weight = (
        total_samples / (num_classes * count)
    )

    # Keep weights within reasonable limits.
    weight = max(
        0.70,
        min(1.50, weight)
    )

    loss_weights.append(weight)


class_weights = torch.tensor(
    loss_weights,
    dtype=torch.float32
).to(DEVICE)


print("\nLoss weights:")

for name, weight in zip(
    class_names,
    loss_weights
):

    print(
        f"{name:18s}: {weight:.3f}"
    )


criterion = nn.CrossEntropyLoss(
    weight=class_weights,
    label_smoothing=0.02
)


# ------------------------------------------------------------
# Optimizer
# ------------------------------------------------------------

optimizer = torch.optim.AdamW(
    model.parameters(),
    lr=LEARNING_RATE,
    weight_decay=WEIGHT_DECAY
)


# ------------------------------------------------------------
# Learning-rate scheduler
# ------------------------------------------------------------

scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
    optimizer,
    mode="max",
    factor=0.5,
    patience=2
)


# ------------------------------------------------------------
# Best model tracking
# ------------------------------------------------------------

best_val_f1 = 0.0
best_val_accuracy = 0.0

epochs_without_improvement = 0


# ------------------------------------------------------------
# Training
# ------------------------------------------------------------

print("\n" + "=" * 70)
print("STARTING V4 TRAINING")
print("=" * 70)


for epoch in range(NUM_EPOCHS):

    # ========================================================
    # TRAIN
    # ========================================================

    model.train()

    train_correct = 0
    train_total = 0

    running_loss = 0.0

    for images, labels in train_loader:

        images = images.to(DEVICE)
        labels = labels.to(DEVICE)

        optimizer.zero_grad()

        outputs = model(images)

        loss = criterion(
            outputs,
            labels
        )

        loss.backward()

        optimizer.step()

        running_loss += (
            loss.item() * images.size(0)
        )

        predictions = torch.argmax(
            outputs,
            dim=1
        )

        train_correct += (
            predictions == labels
        ).sum().item()

        train_total += labels.size(0)


    train_loss = (
        running_loss / train_total
    )

    train_accuracy = (
        train_correct / train_total
    ) * 100


    # ========================================================
    # VALIDATION
    # ========================================================

    model.eval()

    val_predictions = []
    val_labels = []

    val_loss_total = 0.0
    val_total = 0

    with torch.no_grad():

        for images, labels in val_loader:

            images = images.to(DEVICE)
            labels = labels.to(DEVICE)

            outputs = model(images)

            loss = criterion(
                outputs,
                labels
            )

            val_loss_total += (
                loss.item() * images.size(0)
            )

            val_total += labels.size(0)

            predictions = torch.argmax(
                outputs,
                dim=1
            )

            val_predictions.extend(
                predictions.cpu().numpy()
            )

            val_labels.extend(
                labels.cpu().numpy()
            )


    val_loss = (
        val_loss_total / val_total
    )

    val_accuracy = (
        accuracy_score(
            val_labels,
            val_predictions
        ) * 100
    )

    val_macro_f1 = (
        f1_score(
            val_labels,
            val_predictions,
            average="macro"
        ) * 100
    )


    scheduler.step(
        val_macro_f1
    )


    current_lr = optimizer.param_groups[0]["lr"]


    print(
        f"\nEpoch {epoch + 1}/{NUM_EPOCHS}"
    )

    print(
        f"Train Loss: {train_loss:.4f}"
    )

    print(
        f"Train Accuracy: {train_accuracy:.2f}%"
    )

    print(
        f"Val Loss: {val_loss:.4f}"
    )

    print(
        f"Val Accuracy: {val_accuracy:.2f}%"
    )

    print(
        f"Val Macro-F1: {val_macro_f1:.2f}%"
    )

    print(
        f"Learning Rate: {current_lr:.6f}"
    )


    # ========================================================
    # SAVE BEST MODEL
    # ========================================================

    if val_macro_f1 > best_val_f1:

        best_val_f1 = val_macro_f1
        best_val_accuracy = val_accuracy

        epochs_without_improvement = 0

        torch.save(
            {
                "model_state_dict":
                    model.state_dict(),

                "class_names":
                    class_names,

                "image_size":
                    IMAGE_SIZE,

                "model_name":
                    "ResNet18",

                "training_type":
                    "APTOS + V3 combined",

                "best_val_macro_f1":
                    best_val_f1,

                "best_val_accuracy":
                    best_val_accuracy
            },
            MODEL_PATH
        )

        print(
            "\n*** NEW BEST V4 MODEL SAVED ***"
        )

    else:

        epochs_without_improvement += 1

        print(
            f"\nNo improvement "
            f"({epochs_without_improvement}/{PATIENCE})"
        )


    # ========================================================
    # EARLY STOPPING
    # ========================================================

    if epochs_without_improvement >= PATIENCE:

        print(
            "\nEarly stopping triggered."
        )

        break


# ------------------------------------------------------------
# Final information
# ------------------------------------------------------------

print("\n" + "=" * 70)
print("V4 TRAINING COMPLETED")
print("=" * 70)

print(
    f"\nBest Validation Accuracy: "
    f"{best_val_accuracy:.2f}%"
)

print(
    f"Best Validation Macro-F1: "
    f"{best_val_f1:.2f}%"
)

print(
    f"\nSaved model:"
)

print(
    MODEL_PATH
)

print("\nExisting models were NOT modified.")

print("=" * 70)
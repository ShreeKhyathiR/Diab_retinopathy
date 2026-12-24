from pathlib import Path
import copy

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets, transforms, models
from sklearn.metrics import f1_score, accuracy_score


# ============================================================
# V3 CONFIGURATION
# ============================================================

DATA_DIR = Path("v3_dataset_split")
MODEL_DIR = Path("dr_model")
MODEL_PATH = MODEL_DIR / "dr_model_v3.pth"

IMAGE_SIZE = 224
BATCH_SIZE = 16
NUM_EPOCHS = 10

LEARNING_RATE = 0.0001
WEIGHT_DECAY = 0.0001

PATIENCE = 3

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

print("=" * 65)
print("DIABETIC RETINOPATHY - V3 TRAINING")
print("=" * 65)
print(f"Device: {DEVICE}")
print(f"Dataset: {DATA_DIR}")
print(f"Output: {MODEL_PATH}")
print("=" * 65)


# ============================================================
# CHECK DATASET
# ============================================================

TRAIN_DIR = DATA_DIR / "train"
VAL_DIR = DATA_DIR / "val"

if not TRAIN_DIR.exists():
    raise FileNotFoundError(f"Training folder not found: {TRAIN_DIR}")

if not VAL_DIR.exists():
    raise FileNotFoundError(f"Validation folder not found: {VAL_DIR}")


# ============================================================
# TRANSFORMS
# ============================================================

train_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),

    transforms.RandomHorizontalFlip(p=0.5),

    transforms.RandomRotation(degrees=8),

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


# ============================================================
# LOAD DATASET
# ============================================================

train_dataset = datasets.ImageFolder(
    TRAIN_DIR,
    transform=train_transform
)

val_dataset = datasets.ImageFolder(
    VAL_DIR,
    transform=val_transform
)

class_names = train_dataset.classes

print()
print("Classes detected:")
for i, name in enumerate(class_names):
    print(f"  {i}: {name}")

print()
print(f"Training images:   {len(train_dataset)}")
print(f"Validation images: {len(val_dataset)}")


if train_dataset.classes != val_dataset.classes:
    raise RuntimeError(
        "Training and validation classes do not match."
    )


# ============================================================
# DATALOADERS
# ============================================================

train_loader = DataLoader(
    train_dataset,
    batch_size=BATCH_SIZE,
    shuffle=True,
    num_workers=0
)

val_loader = DataLoader(
    val_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0
)


# ============================================================
# CALCULATE CLASS WEIGHTS
# ============================================================

class_counts = []

for class_name in class_names:
    class_folder = TRAIN_DIR / class_name

    count = len([
        p for p in class_folder.iterdir()
        if p.is_file()
    ])

    class_counts.append(count)


print()
print("Training class distribution:")

for name, count in zip(class_names, class_counts):
    print(f"  {name:18} {count}")


# Square-root inverse frequency weighting.
# This gives more attention to minority classes without
# excessively suppressing the majority classes.

total = sum(class_counts)

class_weights = [
    (total / count) ** 0.5
    for count in class_counts
]

mean_weight = sum(class_weights) / len(class_weights)

class_weights = [
    weight / mean_weight
    for weight in class_weights
]

# Keep weights within a reasonable range.
class_weights = [
    min(max(weight, 0.70), 1.80)
    for weight in class_weights
]

class_weights_tensor = torch.tensor(
    class_weights,
    dtype=torch.float32,
    device=DEVICE
)

print()
print("Class weights:")

for name, weight in zip(class_names, class_weights):
    print(f"  {name:18} {weight:.3f}")


# ============================================================
# CREATE MODEL
# ============================================================

print()
print("Loading pretrained ResNet18...")

try:
    model = models.resnet18(
        weights=models.ResNet18_Weights.DEFAULT
    )
except Exception as e:
    print()
    print("Could not download pretrained weights.")
    print("Using ResNet18 architecture without pretrained weights.")
    print(f"Reason: {e}")

    model = models.resnet18(weights=None)


# Replace final classification layer.

model.fc = nn.Linear(
    model.fc.in_features,
    len(class_names)
)

model = model.to(DEVICE)


# ============================================================
# LOSS FUNCTION
# ============================================================

criterion = nn.CrossEntropyLoss(
    weight=class_weights_tensor,
    label_smoothing=0.02
)


# ============================================================
# OPTIMIZER
# ============================================================

optimizer = torch.optim.AdamW(
    model.parameters(),
    lr=LEARNING_RATE,
    weight_decay=WEIGHT_DECAY
)


# ============================================================
# LEARNING RATE SCHEDULER
# ============================================================

scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
    optimizer,
    mode="max",
    factor=0.5,
    patience=1
)


# ============================================================
# TRAINING VARIABLES
# ============================================================

best_val_f1 = -1.0
best_val_accuracy = 0.0
best_model_state = None

epochs_without_improvement = 0


# ============================================================
# TRAINING LOOP
# ============================================================

for epoch in range(NUM_EPOCHS):

    print()
    print("=" * 65)
    print(f"Epoch {epoch + 1}/{NUM_EPOCHS}")
    print("=" * 65)

    # --------------------------------------------------------
    # TRAIN
    # --------------------------------------------------------

    model.train()

    running_loss = 0.0
    train_correct = 0
    train_total = 0

    for batch_index, (images, labels) in enumerate(train_loader):

        images = images.to(DEVICE)
        labels = labels.to(DEVICE)

        optimizer.zero_grad()

        outputs = model(images)

        loss = criterion(outputs, labels)

        loss.backward()

        optimizer.step()

        running_loss += loss.item() * images.size(0)

        predictions = torch.argmax(
            outputs,
            dim=1
        )

        train_correct += (
            predictions == labels
        ).sum().item()

        train_total += labels.size(0)

        if (batch_index + 1) % 20 == 0:
            print(
                f"  Batch {batch_index + 1}/{len(train_loader)}"
            )

    train_loss = running_loss / train_total
    train_accuracy = train_correct / train_total


    # --------------------------------------------------------
    # VALIDATION
    # --------------------------------------------------------

    model.eval()

    val_loss_total = 0.0

    all_labels = []
    all_predictions = []

    with torch.no_grad():

        for images, labels in val_loader:

            images = images.to(DEVICE)
            labels = labels.to(DEVICE)

            outputs = model(images)

            loss = criterion(outputs, labels)

            val_loss_total += (
                loss.item() * images.size(0)
            )

            predictions = torch.argmax(
                outputs,
                dim=1
            )

            all_labels.extend(
                labels.cpu().numpy()
            )

            all_predictions.extend(
                predictions.cpu().numpy()
            )

    val_loss = val_loss_total / len(val_dataset)

    val_accuracy = accuracy_score(
        all_labels,
        all_predictions
    )

    val_macro_f1 = f1_score(
        all_labels,
        all_predictions,
        average="macro",
        zero_division=0
    )

    print()
    print(f"Train Loss:       {train_loss:.4f}")
    print(f"Train Accuracy:   {train_accuracy * 100:.2f}%")
    print(f"Validation Loss:  {val_loss:.4f}")
    print(f"Validation Acc:   {val_accuracy * 100:.2f}%")
    print(f"Validation Macro F1: {val_macro_f1 * 100:.2f}%")

    scheduler.step(val_macro_f1)

    current_lr = optimizer.param_groups[0]["lr"]

    print(f"Learning Rate:     {current_lr:.8f}")


    # --------------------------------------------------------
    # SAVE BEST MODEL
    # --------------------------------------------------------

    if val_macro_f1 > best_val_f1:

        best_val_f1 = val_macro_f1
        best_val_accuracy = val_accuracy

        best_model_state = copy.deepcopy(
            model.state_dict()
        )

        epochs_without_improvement = 0

        print()
        print("★ New best V3 model found.")

    else:

        epochs_without_improvement += 1

        print()
        print(
            f"No improvement for "
            f"{epochs_without_improvement} epoch(s)."
        )


    # --------------------------------------------------------
    # EARLY STOPPING
    # --------------------------------------------------------

    if epochs_without_improvement >= PATIENCE:

        print()
        print("Early stopping activated.")

        break


# ============================================================
# SAVE BEST MODEL
# ============================================================

if best_model_state is None:
    raise RuntimeError(
        "No trained model was produced."
    )

model.load_state_dict(best_model_state)

MODEL_DIR.mkdir(
    parents=True,
    exist_ok=True
)

checkpoint = {
    "model_state_dict": model.state_dict(),
    "class_names": class_names,
    "image_size": IMAGE_SIZE,
    "model_name": "resnet18",
    "validation_macro_f1": best_val_f1,
    "validation_accuracy": best_val_accuracy
}

torch.save(
    checkpoint,
    MODEL_PATH
)


# ============================================================
# FINAL MESSAGE
# ============================================================

print()
print("=" * 65)
print("V3 TRAINING COMPLETED")
print("=" * 65)

print(
    f"Best validation accuracy: "
    f"{best_val_accuracy * 100:.2f}%"
)

print(
    f"Best validation Macro F1: "
    f"{best_val_f1 * 100:.2f}%"
)

print()
print(f"V3 model saved to:")
print(MODEL_PATH)

print()
print("IMPORTANT:")
print("The existing dr_model.pth was NOT changed.")
print("V3 was saved separately as dr_model_v3.pth.")
print("=" * 65)
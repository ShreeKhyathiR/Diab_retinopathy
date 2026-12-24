from pathlib import Path
import copy
import random
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, WeightedRandomSampler
from torchvision import transforms, models, datasets
from sklearn.metrics import confusion_matrix, classification_report

# ============================================================
# DIABETIC RETINOPATHY - BALANCED RESNET18 TRAINING
# ============================================================

DATA_DIR = Path("dataset_split")
MODEL_DIR = Path("dr_model")
MODEL_PATH = MODEL_DIR / "dr_model.pth"

IMAGE_SIZE = 224
BATCH_SIZE = 16
NUM_EPOCHS = 25
WARMUP_EPOCHS = 3
EARLY_STOPPING_PATIENCE = 7

SEED = 42

random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

print()
print("=" * 70)
print("BALANCED DIABETIC RETINOPATHY RESNET18 TRAINING")
print("=" * 70)
print("Device:", DEVICE)
print("Epochs:", NUM_EPOCHS)
print("Balanced sampling: ENABLED")
print()

train_dir = DATA_DIR / "train"
val_dir = DATA_DIR / "val"
test_dir = DATA_DIR / "test"

# ============================================================
# TRANSFORMS
# ============================================================

train_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.RandomHorizontalFlip(p=0.5),
    transforms.RandomRotation(8),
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

eval_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])

# ============================================================
# DATASETS
# ============================================================

train_dataset = datasets.ImageFolder(
    train_dir,
    transform=train_transform
)

val_dataset = datasets.ImageFolder(
    val_dir,
    transform=eval_transform
)

test_dataset = datasets.ImageFolder(
    test_dir,
    transform=eval_transform
)

class_names = train_dataset.classes

print("=" * 70)
print("DATASET INFORMATION")
print("=" * 70)
print("Training images   :", len(train_dataset))
print("Validation images :", len(val_dataset))
print("Test images       :", len(test_dataset))
print("Classes           :", class_names)
print()

# ============================================================
# CLASS COUNTS
# ============================================================

class_counts = np.bincount(
    train_dataset.targets,
    minlength=len(class_names)
)

print("=" * 70)
print("TRAINING CLASS COUNTS")
print("=" * 70)

for i, class_name in enumerate(class_names):
    print(f"{class_name:20} : {class_counts[i]}")

print()

# ============================================================
# BALANCED SAMPLER
# ============================================================

# Give minority classes more sampling probability.
# This prevents No_DR from dominating every training batch.

class_sample_weights = 1.0 / class_counts

sample_weights = [
    class_sample_weights[target]
    for target in train_dataset.targets
]

sample_weights = torch.DoubleTensor(sample_weights)

sampler = WeightedRandomSampler(
    weights=sample_weights,
    num_samples=len(sample_weights),
    replacement=True
)

print("=" * 70)
print("BALANCED SAMPLING")
print("=" * 70)

for i, class_name in enumerate(class_names):
    print(
        f"{class_name:20} : "
        f"sampling weight {class_sample_weights[i]:.6f}"
    )

print()

train_loader = DataLoader(
    train_dataset,
    batch_size=BATCH_SIZE,
    sampler=sampler,
    num_workers=0
)

val_loader = DataLoader(
    val_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0
)

test_loader = DataLoader(
    test_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0
)

# ============================================================
# MODEL
# ============================================================

print("=" * 70)
print("LOADING PRETRAINED RESNET18")
print("=" * 70)
print()

model = models.resnet18(
    weights=models.ResNet18_Weights.DEFAULT
)

model.fc = nn.Linear(
    model.fc.in_features,
    len(class_names)
)

model = model.to(DEVICE)

# ============================================================
# LOSS
# ============================================================

# Balanced sampler already handles class imbalance.
# Therefore we do NOT stack aggressive class weights on top of it.

criterion = nn.CrossEntropyLoss(
    label_smoothing=0.05
)

# ============================================================
# PHASE 1 - CLASSIFIER WARMUP
# ============================================================

print("=" * 70)
print("PHASE 1: CLASSIFIER WARMUP")
print("=" * 70)
print()

for parameter in model.parameters():
    parameter.requires_grad = False

for parameter in model.fc.parameters():
    parameter.requires_grad = True

optimizer = torch.optim.AdamW(
    model.fc.parameters(),
    lr=0.001,
    weight_decay=1e-4
)

best_val_loss = float("inf")
best_val_accuracy = 0.0
best_state = copy.deepcopy(model.state_dict())

for epoch in range(WARMUP_EPOCHS):

    print(f"Epoch {epoch + 1}/{WARMUP_EPOCHS}")

    model.train()

    running_loss = 0.0
    correct = 0
    total = 0

    for images, labels in train_loader:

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

        correct += (
            predictions == labels
        ).sum().item()

        total += labels.size(0)

    train_loss = running_loss / total
    train_accuracy = correct / total * 100

    model.eval()

    val_loss_total = 0.0
    val_correct = 0
    val_total = 0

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

            val_correct += (
                predictions == labels
            ).sum().item()

            val_total += labels.size(0)

    val_loss = val_loss_total / val_total
    val_accuracy = val_correct / val_total * 100

    print(
        f"Train Loss: {train_loss:.4f} | "
        f"Train Accuracy: {train_accuracy:.2f}%"
    )

    print(
        f"Val Loss:   {val_loss:.4f} | "
        f"Val Accuracy: {val_accuracy:.2f}%"
    )

    if val_loss < best_val_loss:

        best_val_loss = val_loss
        best_val_accuracy = val_accuracy
        best_state = copy.deepcopy(model.state_dict())

        print(
            f"BEST MODEL SAVED: "
            f"{val_accuracy:.2f}%"
        )

    print()

# Restore best warmup state.
model.load_state_dict(best_state)

# ============================================================
# PHASE 2 - FULL FINE TUNING
# ============================================================

print("=" * 70)
print("PHASE 2: FULL RESNET18 FINE-TUNING")
print("=" * 70)
print()

for parameter in model.parameters():
    parameter.requires_grad = True

optimizer = torch.optim.AdamW(
    [
        {
            "params": model.layer1.parameters(),
            "lr": 1e-5
        },
        {
            "params": model.layer2.parameters(),
            "lr": 1e-5
        },
        {
            "params": model.layer3.parameters(),
            "lr": 2e-5
        },
        {
            "params": model.layer4.parameters(),
            "lr": 3e-5
        },
        {
            "params": model.fc.parameters(),
            "lr": 1e-4
        }
    ],
    weight_decay=1e-4
)

scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
    optimizer,
    mode="min",
    factor=0.5,
    patience=2
)

best_val_loss = float("inf")
best_val_accuracy = 0.0
best_state = copy.deepcopy(model.state_dict())

epochs_without_improvement = 0

for epoch in range(NUM_EPOCHS):

    print(
        f"Epoch {epoch + 1}/{NUM_EPOCHS}"
    )

    model.train()

    running_loss = 0.0
    correct = 0
    total = 0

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

        torch.nn.utils.clip_grad_norm_(
            model.parameters(),
            max_norm=5.0
        )

        optimizer.step()

        running_loss += (
            loss.item() * images.size(0)
        )

        predictions = torch.argmax(
            outputs,
            dim=1
        )

        correct += (
            predictions == labels
        ).sum().item()

        total += labels.size(0)

    train_loss = running_loss / total
    train_accuracy = correct / total * 100

    # --------------------------------------------------------
    # VALIDATION
    # --------------------------------------------------------

    model.eval()

    val_loss_total = 0.0
    val_correct = 0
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

            predictions = torch.argmax(
                outputs,
                dim=1
            )

            val_correct += (
                predictions == labels
            ).sum().item()

            val_total += labels.size(0)

    val_loss = val_loss_total / val_total
    val_accuracy = val_correct / val_total * 100

    scheduler.step(val_loss)

    classifier_lr = optimizer.param_groups[-1]["lr"]

    print(
        f"Train Loss: {train_loss:.4f} | "
        f"Train Accuracy: {train_accuracy:.2f}%"
    )

    print(
        f"Val Loss:   {val_loss:.4f} | "
        f"Val Accuracy: {val_accuracy:.2f}%"
    )

    print(
        f"Classifier Learning Rate: "
        f"{classifier_lr:.7f}"
    )

    # --------------------------------------------------------
    # BEST CHECKPOINT
    # --------------------------------------------------------

    if val_loss < best_val_loss:

        best_val_loss = val_loss
        best_val_accuracy = val_accuracy
        best_state = copy.deepcopy(
            model.state_dict()
        )

        epochs_without_improvement = 0

        print(
            f"BEST MODEL SAVED: "
            f"{val_accuracy:.2f}%"
        )

    else:

        epochs_without_improvement += 1

        print(
            f"No improvement for "
            f"{epochs_without_improvement} epoch(s)"
        )

    print()

    if epochs_without_improvement >= EARLY_STOPPING_PATIENCE:

        print("=" * 70)
        print("EARLY STOPPING")
        print("=" * 70)
        print(
            f"No validation improvement for "
            f"{EARLY_STOPPING_PATIENCE} epochs."
        )
        print()

        break

# ============================================================
# RESTORE BEST MODEL
# ============================================================

model.load_state_dict(best_state)

print("=" * 70)
print("BEST VALIDATION MODEL RESTORED")
print("=" * 70)
print(
    f"Best Validation Accuracy: "
    f"{best_val_accuracy:.2f}%"
)
print()

# ============================================================
# FINAL TEST EVALUATION
# ============================================================

model.eval()

all_preds = []
all_targets = []

with torch.no_grad():

    for images, labels in test_loader:

        images = images.to(DEVICE)

        outputs = model(images)

        predictions = torch.argmax(
            outputs,
            dim=1
        )

        all_preds.extend(
            predictions.cpu().numpy()
        )

        all_targets.extend(
            labels.numpy()
        )

all_preds = np.array(all_preds)
all_targets = np.array(all_targets)

test_accuracy = (
    (all_preds == all_targets).mean()
    * 100
)

print("=" * 70)
print("FINAL TEST RESULT")
print("=" * 70)
print(
    f"Test Accuracy: "
    f"{test_accuracy:.2f}%"
)
print()

# ============================================================
# CONFUSION MATRIX
# ============================================================

cm = confusion_matrix(
    all_targets,
    all_preds,
    labels=list(range(len(class_names)))
)

print("=" * 70)
print("CONFUSION MATRIX")
print("=" * 70)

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

# ============================================================
# CLASSIFICATION REPORT
# ============================================================

print("=" * 70)
print("CLASSIFICATION REPORT")
print("=" * 70)

print(
    classification_report(
        all_targets,
        all_preds,
        labels=list(range(len(class_names))),
        target_names=class_names,
        digits=4,
        zero_division=0
    )
)

# ============================================================
# SAVE MODEL
# ============================================================

MODEL_DIR.mkdir(
    parents=True,
    exist_ok=True
)

torch.save(
    {
        "model_state_dict": model.state_dict(),
        "class_names": class_names,
        "image_size": IMAGE_SIZE
    },
    MODEL_PATH
)

print("=" * 70)
print("MODEL SAVED")
print("=" * 70)
print(
    "Model:",
    MODEL_PATH
)
print()

print("=" * 70)
print("TRAINING COMPLETED")
print("=" * 70)

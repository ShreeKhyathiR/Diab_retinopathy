from pathlib import Path
import copy
import numpy as np

import torch
import torch.nn as nn
import torch.optim as optim

from torch.utils.data import DataLoader
from torchvision import datasets, transforms, models

from sklearn.metrics import classification_report, confusion_matrix, f1_score


# ============================================================
# CONFIGURATION
# ============================================================

DATA_DIR = Path("dataset_split")
MODEL_DIR = Path("dr_model")

MODEL_PATH = MODEL_DIR / "dr_model_v2.pth"

IMAGE_SIZE = 224
BATCH_SIZE = 16
NUM_EPOCHS = 20

WARMUP_EPOCHS = 2
EARLY_STOPPING_PATIENCE = 5

DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)


# ============================================================
# DISPLAY
# ============================================================

print()
print("=" * 70)
print("DIABETIC RETINOPATHY MODEL V2 TRAINING")
print("=" * 70)

print()
print("Device:", DEVICE)
print("Output model:", MODEL_PATH)
print("Epochs:", NUM_EPOCHS)
print("Batch size:", BATCH_SIZE)
print("Loss: Focal Loss")
print("Balanced sampler: DISABLED")
print()


# ============================================================
# DATA TRANSFORMS
# ============================================================

train_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),

    transforms.RandomHorizontalFlip(p=0.5),

    transforms.RandomRotation(
        degrees=7
    ),

    transforms.RandomAffine(
        degrees=0,
        translate=(0.03, 0.03),
        scale=(0.97, 1.03)
    ),

    transforms.ColorJitter(
        brightness=0.08,
        contrast=0.08,
        saturation=0.03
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

train_dir = DATA_DIR / "train"
val_dir = DATA_DIR / "val"
test_dir = DATA_DIR / "test"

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

print("Classes:", class_names)

print()
print("Dataset sizes:")
print("Train:", len(train_dataset))
print("Validation:", len(val_dataset))
print("Test:", len(test_dataset))

print()
print("Class counts:")

class_counts = np.bincount(
    train_dataset.targets,
    minlength=len(class_names)
)

for index, class_name in enumerate(class_names):
    print(
        f"{class_name:20} : {class_counts[index]}"
    )


# ============================================================
# DATALOADERS
# ============================================================

train_loader = DataLoader(
    train_dataset,
    batch_size=BATCH_SIZE,
    shuffle=True,
    num_workers=0,
    pin_memory=False
)

val_loader = DataLoader(
    val_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0,
    pin_memory=False
)

test_loader = DataLoader(
    test_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0,
    pin_memory=False
)


# ============================================================
# CLASS WEIGHTS
# ============================================================

# Use square-root inverse-frequency weighting.
# This gives minority classes more importance without
# excessively overpowering the majority class.

total_samples = class_counts.sum()

raw_weights = total_samples / (
    len(class_names) * class_counts
)

class_weights = np.sqrt(raw_weights)

# Normalize around 1.0
class_weights = class_weights / class_weights.mean()

# Limit extreme values
class_weights = np.clip(
    class_weights,
    0.70,
    1.80
)

class_weights_tensor = torch.tensor(
    class_weights,
    dtype=torch.float32,
    device=DEVICE
)

print()
print("Class weights:")

for index, class_name in enumerate(class_names):
    print(
        f"{class_name:20} : "
        f"{class_weights[index]:.3f}"
    )


# ============================================================
# MODEL
# ============================================================

print()
print("Loading pretrained ResNet18...")

try:
    model = models.resnet18(
        weights=models.ResNet18_Weights.DEFAULT
    )
except Exception:
    print()
    print("WARNING: Could not load pretrained weights.")
    print("Using ResNet18 without pretrained weights.")

    model = models.resnet18(
        weights=None
    )


model.fc = nn.Linear(
    model.fc.in_features,
    len(class_names)
)

model = model.to(DEVICE)


# ============================================================
# FOCAL LOSS
# ============================================================

class FocalLoss(nn.Module):

    def __init__(
        self,
        alpha=None,
        gamma=2.0
    ):
        super().__init__()

        self.alpha = alpha
        self.gamma = gamma

    def forward(
        self,
        inputs,
        targets
    ):

        log_prob = torch.log_softmax(
            inputs,
            dim=1
        )

        prob = torch.exp(log_prob)

        target_log_prob = log_prob.gather(
            1,
            targets.unsqueeze(1)
        ).squeeze(1)

        target_prob = prob.gather(
            1,
            targets.unsqueeze(1)
        ).squeeze(1)

        focal_factor = (
            1.0 - target_prob
        ) ** self.gamma

        loss = -focal_factor * target_log_prob

        if self.alpha is not None:
            alpha_factor = self.alpha[targets]
            loss = loss * alpha_factor

        return loss.mean()


criterion = FocalLoss(
    alpha=class_weights_tensor,
    gamma=2.0
)


# ============================================================
# VALIDATION FUNCTION
# ============================================================

def evaluate_model(model, loader):

    model.eval()

    all_predictions = []
    all_targets = []

    total_loss = 0.0
    total_samples_eval = 0

    with torch.no_grad():

        for images, labels in loader:

            images = images.to(DEVICE)
            labels = labels.to(DEVICE)

            outputs = model(images)

            loss = criterion(
                outputs,
                labels
            )

            batch_size = labels.size(0)

            total_loss += (
                loss.item() * batch_size
            )

            total_samples_eval += batch_size

            predictions = torch.argmax(
                outputs,
                dim=1
            )

            all_predictions.extend(
                predictions.cpu().numpy()
            )

            all_targets.extend(
                labels.cpu().numpy()
            )

    average_loss = (
        total_loss / total_samples_eval
    )

    accuracy = np.mean(
        np.array(all_predictions)
        ==
        np.array(all_targets)
    )

    macro_f1 = f1_score(
        all_targets,
        all_predictions,
        average="macro",
        zero_division=0
    )

    return (
        average_loss,
        accuracy,
        macro_f1,
        all_targets,
        all_predictions
    )


# ============================================================
# TRAINING FUNCTION
# ============================================================

def train_one_epoch(
    model,
    loader,
    optimizer
):

    model.train()

    total_loss = 0.0
    correct = 0
    total = 0

    for images, labels in loader:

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
            max_norm=2.0
        )

        optimizer.step()

        total_loss += (
            loss.item()
            *
            labels.size(0)
        )

        predictions = torch.argmax(
            outputs,
            dim=1
        )

        correct += (
            predictions == labels
        ).sum().item()

        total += labels.size(0)

    return (
        total_loss / total,
        correct / total
    )


# ============================================================
# PHASE 1 - WARMUP
# ============================================================

print()
print("=" * 70)
print("PHASE 1 - CLASSIFIER WARMUP")
print("=" * 70)

for parameter in model.parameters():
    parameter.requires_grad = False

for parameter in model.fc.parameters():
    parameter.requires_grad = True


optimizer = optim.AdamW(
    model.fc.parameters(),
    lr=0.001,
    weight_decay=1e-4
)


best_macro_f1 = -1.0
best_model_state = None
epochs_without_improvement = 0


for epoch in range(
    1,
    WARMUP_EPOCHS + 1
):

    train_loss, train_acc = train_one_epoch(
        model,
        train_loader,
        optimizer
    )

    val_loss, val_acc, val_f1, _, _ = evaluate_model(
        model,
        val_loader
    )

    print()
    print(
        f"Warmup Epoch "
        f"{epoch}/{WARMUP_EPOCHS}"
    )

    print(
        f"Train Loss: {train_loss:.4f}"
    )

    print(
        f"Train Accuracy: "
        f"{train_acc * 100:.2f}%"
    )

    print(
        f"Val Loss: {val_loss:.4f}"
    )

    print(
        f"Val Accuracy: "
        f"{val_acc * 100:.2f}%"
    )

    print(
        f"Val Macro-F1: "
        f"{val_f1 * 100:.2f}%"
    )

    if val_f1 > best_macro_f1:

        best_macro_f1 = val_f1

        best_model_state = copy.deepcopy(
            model.state_dict()
        )

        print("* Best checkpoint saved")


# ============================================================
# PHASE 2 - FULL FINE TUNING
# ============================================================

print()
print("=" * 70)
print("PHASE 2 - FULL RESNET18 FINE TUNING")
print("=" * 70)


for parameter in model.parameters():
    parameter.requires_grad = True


optimizer = optim.AdamW(
    [
        {
            "params": model.layer1.parameters(),
            "lr": 1e-5
        },
        {
            "params": model.layer2.parameters(),
            "lr": 1.5e-5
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


scheduler = optim.lr_scheduler.ReduceLROnPlateau(
    optimizer,
    mode="max",
    factor=0.5,
    patience=2,
    min_lr=1e-6
)


epochs_without_improvement = 0


for epoch in range(
    WARMUP_EPOCHS + 1,
    NUM_EPOCHS + 1
):

    train_loss, train_acc = train_one_epoch(
        model,
        train_loader,
        optimizer
    )

    val_loss, val_acc, val_f1, _, _ = evaluate_model(
        model,
        val_loader
    )

    scheduler.step(val_f1)

    print()
    print(
        f"Fine Tune Epoch "
        f"{epoch}/{NUM_EPOCHS}"
    )

    print(
        f"Train Loss: {train_loss:.4f}"
    )

    print(
        f"Train Accuracy: "
        f"{train_acc * 100:.2f}%"
    )

    print(
        f"Val Loss: {val_loss:.4f}"
    )

    print(
        f"Val Accuracy: "
        f"{val_acc * 100:.2f}%"
    )

    print(
        f"Val Macro-F1: "
        f"{val_f1 * 100:.2f}%"
    )

    current_lr = optimizer.param_groups[-1]["lr"]

    print(
        f"Learning Rate: {current_lr:.7f}"
    )

    if val_f1 > best_macro_f1:

        best_macro_f1 = val_f1

        best_model_state = copy.deepcopy(
            model.state_dict()
        )

        epochs_without_improvement = 0

        print("* BEST MACRO-F1 CHECKPOINT")

    else:

        epochs_without_improvement += 1

        print(
            "No improvement:",
            epochs_without_improvement
        )

    if epochs_without_improvement >= EARLY_STOPPING_PATIENCE:

        print()
        print("EARLY STOPPING")

        break


# ============================================================
# RESTORE BEST MODEL
# ============================================================

print()
print("=" * 70)
print("RESTORING BEST MODEL")
print("=" * 70)

if best_model_state is not None:

    model.load_state_dict(
        best_model_state
    )

    print(
        f"Best Validation Macro-F1: "
        f"{best_macro_f1 * 100:.2f}%"
    )


# ============================================================
# TEST EVALUATION
# ============================================================

print()
print("=" * 70)
print("FINAL TEST EVALUATION")
print("=" * 70)


test_loss, test_acc, test_f1, test_targets, test_predictions = evaluate_model(
    model,
    test_loader
)


print()
print(
    f"Test Accuracy: "
    f"{test_acc * 100:.2f}%"
)

print(
    f"Test Macro-F1: "
    f"{test_f1 * 100:.2f}%"
)


# ============================================================
# CONFUSION MATRIX
# ============================================================

print()
print("CONFUSION MATRIX")

cm = confusion_matrix(
    test_targets,
    test_predictions
)

print()
print(
    "Actual / Predicted"
)

print(
    f"{'':20}",
    end=""
)

for class_name in class_names:
    print(
        f"{class_name:18}",
        end=""
    )

print()

for index, class_name in enumerate(class_names):

    print(
        f"{class_name:20}",
        end=""
    )

    for value in cm[index]:

        print(
            f"{value:<18}",
            end=""
        )

    print()


# ============================================================
# CLASSIFICATION REPORT
# ============================================================

print()
print("CLASSIFICATION REPORT")
print()

print(
    classification_report(
        test_targets,
        test_predictions,
        target_names=class_names,
        digits=4,
        zero_division=0
    )
)


# ============================================================
# SAVE V2 MODEL
# ============================================================

MODEL_DIR.mkdir(
    parents=True,
    exist_ok=True
)

checkpoint = {
    "model_state_dict": model.state_dict(),
    "class_names": class_names,
    "image_size": IMAGE_SIZE,
    "model_name": "resnet18",
    "version": "v2"
}

torch.save(
    checkpoint,
    MODEL_PATH
)


print()
print("=" * 70)
print("MODEL SAVED")
print("=" * 70)

print()
print(
    "Saved:",
    MODEL_PATH
)

print()
print("IMPORTANT:")
print("Your original dr_model.pth was NOT changed.")

print()
print("=" * 70)
print("V2 TRAINING COMPLETED")
print("=" * 70)
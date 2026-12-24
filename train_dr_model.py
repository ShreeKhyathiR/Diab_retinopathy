from pathlib import Path
import copy
import torch
import torch.nn as nn
import torch.optim as optim
from torchvision import datasets, transforms, models
from torch.utils.data import DataLoader
from sklearn.metrics import confusion_matrix, classification_report

DATA_DIR = Path("dataset_split")
MODEL_DIR = Path("dr_model")
MODEL_PATH = MODEL_DIR / "dr_model.pth"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

BATCH_SIZE = 16
NUM_EPOCHS = 20
EARLY_STOPPING_PATIENCE = 5
IMAGE_SIZE = 224

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

print()
print("=" * 70)
print("DIABETIC RETINOPATHY MODEL TRAINING")
print("=" * 70)
print("DEVICE:", DEVICE)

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

val_test_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])

train_dataset = datasets.ImageFolder(
    DATA_DIR / "train",
    transform=train_transform
)
val_dataset = datasets.ImageFolder(
    DATA_DIR / "val",
    transform=val_test_transform
)
test_dataset = datasets.ImageFolder(
    DATA_DIR / "test",
    transform=val_test_transform
)

print()
print("=" * 70)
print("DATASET INFORMATION")
print("=" * 70)
print("Training images   :", len(train_dataset))
print("Validation images :", len(val_dataset))
print("Test images       :", len(test_dataset))
print("Classes           :", train_dataset.classes)

if train_dataset.classes != val_dataset.classes:
    raise RuntimeError("ERROR: Train and validation class order is different.")
if train_dataset.classes != test_dataset.classes:
    raise RuntimeError("ERROR: Train and test class order is different.")

train_loader = DataLoader(
    train_dataset, batch_size=BATCH_SIZE,
    shuffle=True, num_workers=0
)
val_loader = DataLoader(
    val_dataset, batch_size=BATCH_SIZE,
    shuffle=False, num_workers=0
)
test_loader = DataLoader(
    test_dataset, batch_size=BATCH_SIZE,
    shuffle=False, num_workers=0
)

print()
print("=" * 70)
print("TRAINING CLASS COUNTS")
print("=" * 70)

class_counts = []
for class_index, class_name in enumerate(train_dataset.classes):
    count = sum(
        1 for _, label in train_dataset.samples
        if label == class_index
    )
    class_counts.append(count)
    print(f"{class_name:20} : {count}")

total_images = sum(class_counts)
number_of_classes = len(class_counts)

class_weights = [
    total_images / (number_of_classes * count)
    for count in class_counts
]
class_weights = torch.tensor(
    class_weights, dtype=torch.float32
).to(DEVICE)

print()
print("CLASS WEIGHTS:", class_weights)
print("CLASS ORDER:", train_dataset.classes)

print()
print("=" * 70)
print("LOADING PRETRAINED RESNET18")
print("=" * 70)

weights = models.ResNet18_Weights.DEFAULT
model = models.resnet18(weights=weights)

model.fc = nn.Linear(
    model.fc.in_features,
    len(train_dataset.classes)
)
model = model.to(DEVICE)

criterion = nn.CrossEntropyLoss(
    weight=class_weights,
    label_smoothing=0.05
)

# ------------------------------------------------------------
# PHASE 1: train only the new classifier
# ------------------------------------------------------------

for parameter in model.parameters():
    parameter.requires_grad = False

for parameter in model.fc.parameters():
    parameter.requires_grad = True

optimizer = optim.AdamW(
    model.fc.parameters(),
    lr=0.001,
    weight_decay=0.0001
)

def train_one_epoch():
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
        predicted = torch.argmax(outputs, dim=1)
        total += labels.size(0)
        correct += (predicted == labels).sum().item()

    return running_loss / total, 100.0 * correct / total

def validate():
    model.eval()
    running_loss = 0.0
    correct = 0
    total = 0

    with torch.no_grad():
        for images, labels in val_loader:
            images = images.to(DEVICE)
            labels = labels.to(DEVICE)

            outputs = model(images)
            loss = criterion(outputs, labels)

            running_loss += loss.item() * images.size(0)
            predicted = torch.argmax(outputs, dim=1)
            total += labels.size(0)
            correct += (predicted == labels).sum().item()

    return running_loss / total, 100.0 * correct / total

def save_best_model():
    torch.save(
        {
            "model_state_dict": copy.deepcopy(model.state_dict()),
            "class_names": train_dataset.classes,
            "image_size": IMAGE_SIZE
        },
        MODEL_PATH
    )

print()
print("=" * 70)
print("PHASE 1: CLASSIFIER TRAINING")
print("=" * 70)

best_phase1_accuracy = 0.0

for epoch in range(3):
    train_loss, train_accuracy = train_one_epoch()
    val_loss, val_accuracy = validate()

    print()
    print(f"Epoch {epoch + 1}/3")
    print(
        f"Train Loss: {train_loss:.4f} | "
        f"Train Accuracy: {train_accuracy:.2f}%"
    )
    print(
        f"Val Loss:   {val_loss:.4f} | "
        f"Val Accuracy: {val_accuracy:.2f}%"
    )

    if val_accuracy > best_phase1_accuracy:
        best_phase1_accuracy = val_accuracy
        save_best_model()
        print(f"BEST PHASE 1 MODEL SAVED: {val_accuracy:.2f}%")

# ------------------------------------------------------------
# PHASE 2: fine-tune the complete network
# ------------------------------------------------------------

print()
print("=" * 70)
print("PHASE 2: FINE-TUNING RESNET18")
print("=" * 70)

for parameter in model.parameters():
    parameter.requires_grad = True

optimizer = optim.AdamW(
    [
        {"params": model.layer1.parameters(), "lr": 0.00001},
        {"params": model.layer2.parameters(), "lr": 0.00001},
        {"params": model.layer3.parameters(), "lr": 0.00002},
        {"params": model.layer4.parameters(), "lr": 0.00003},
        {"params": model.fc.parameters(), "lr": 0.0001}
    ],
    weight_decay=0.0001
)

scheduler = optim.lr_scheduler.ReduceLROnPlateau(
    optimizer,
    mode="min",
    patience=2,
    factor=0.5
)

checkpoint = torch.load(MODEL_PATH, map_location=DEVICE)
model.load_state_dict(checkpoint["model_state_dict"])

best_val_accuracy = 0.0
epochs_without_improvement = 0

for epoch in range(NUM_EPOCHS):
    train_loss, train_accuracy = train_one_epoch()
    val_loss, val_accuracy = validate()
    scheduler.step(val_loss)

    print()
    print(f"Epoch {epoch + 1}/{NUM_EPOCHS}")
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
        f"{optimizer.param_groups[-1]['lr']:.7f}"
    )

    if val_accuracy > best_val_accuracy:
        best_val_accuracy = val_accuracy
        save_best_model()
        epochs_without_improvement = 0
        print(f"BEST MODEL SAVED: {val_accuracy:.2f}%")
    else:
        epochs_without_improvement += 1
        print(
            f"No improvement for "
            f"{epochs_without_improvement} epoch(s)"
        )

    if epochs_without_improvement >= EARLY_STOPPING_PATIENCE:
        print()
        print("Early stopping triggered.")
        break

# ------------------------------------------------------------
# FINAL TEST EVALUATION
# ------------------------------------------------------------

print()
print("=" * 70)
print("FINAL TEST EVALUATION")
print("=" * 70)

checkpoint = torch.load(MODEL_PATH, map_location=DEVICE)
model.load_state_dict(checkpoint["model_state_dict"])
model.eval()

all_labels = []
all_predictions = []

with torch.no_grad():
    for images, labels in test_loader:
        images = images.to(DEVICE)
        outputs = model(images)
        predictions = torch.argmax(outputs, dim=1)

        all_labels.extend(labels.numpy().tolist())
        all_predictions.extend(predictions.cpu().numpy().tolist())

correct = sum(
    true == predicted
    for true, predicted in zip(all_labels, all_predictions)
)
total = len(all_labels)
test_accuracy = 100.0 * correct / total

print()
print(f"TEST ACCURACY: {test_accuracy:.2f}%")
print(f"BEST VALIDATION ACCURACY: {best_val_accuracy:.2f}%")

print()
print("=" * 70)
print("CONFUSION MATRIX")
print("=" * 70)
print("Rows = Actual Class")
print("Columns = Predicted Class")
print()
print("Classes:", train_dataset.classes)
print()
print(confusion_matrix(all_labels, all_predictions))

print()
print("=" * 70)
print("PER-CLASS PERFORMANCE")
print("=" * 70)

print(
    classification_report(
        all_labels,
        all_predictions,
        target_names=train_dataset.classes,
        digits=4,
        zero_division=0
    )
)

print()
print("=" * 70)
print("MODEL INFORMATION")
print("=" * 70)
print("Model         : ResNet18")
print("Image size    :", IMAGE_SIZE)
print("Classes       :", train_dataset.classes)
print("Test images   :", total)
print("Test accuracy :", f"{test_accuracy:.2f}%")
print("Best val acc. :", f"{best_val_accuracy:.2f}%")
print()
print("MODEL SAVED AT:")
print(MODEL_PATH)
print()
print("=" * 70)
print("TRAINING COMPLETED SUCCESSFULLY")
print("=" * 70)

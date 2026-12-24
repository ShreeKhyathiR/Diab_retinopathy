from pathlib import Path

import torch
import torch.nn as nn
from torchvision import transforms, models
from PIL import Image


DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)

IMAGE_SIZE = 224


# ============================================================
# MODELS
# ============================================================

MODELS = {
    "ORIGINAL MODEL": Path("dr_model") / "dr_model.pth",
    "V2 MODEL": Path("dr_model") / "dr_model_v2.pth",
}


# ============================================================
# TEST IMAGES
# ============================================================

IMAGES = [
    (
        "MODERATE IMAGE",
        Path(
            r"C:\Users\Dell\OneDrive\Desktop\diabetes AI\dataset_split\test\Moderate\01c7808d901d.png"
        ),
    ),
    (
        "SEVERE IMAGE",
        Path(
            r"C:\Users\Dell\OneDrive\Desktop\diabetes AI\dataset_split\test\Severe\0cb14014117d.png"
        ),
    ),
]


# ============================================================
# TRANSFORM
# ============================================================

transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    ),
])


# ============================================================
# LOAD MODEL
# ============================================================

def load_model(model_path):

    checkpoint = torch.load(
        model_path,
        map_location=DEVICE
    )

    class_names = checkpoint["class_names"]
    image_size = checkpoint["image_size"]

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

    return model, class_names, image_size


# ============================================================
# PREDICT
# ============================================================

def predict(model, class_names, image_path):

    image = Image.open(
        image_path
    ).convert("RGB")

    image_tensor = transform(
        image
    )

    image_tensor = image_tensor.unsqueeze(0)
    image_tensor = image_tensor.to(DEVICE)

    with torch.no_grad():

        outputs = model(
            image_tensor
        )

        probabilities = torch.softmax(
            outputs,
            dim=1
        )

        predicted_index = torch.argmax(
            probabilities,
            dim=1
        ).item()

    predicted_class = class_names[
        predicted_index
    ]

    confidence = (
        probabilities[0][predicted_index].item()
        * 100
    )

    return predicted_class, confidence, probabilities


# ============================================================
# MAIN
# ============================================================

print()
print("=" * 75)
print("DIABETIC RETINOPATHY MODEL COMPARISON")
print("=" * 75)

print()
print("Device:", DEVICE)


# Load both models

loaded_models = {}

for model_name, model_path in MODELS.items():

    print()
    print("Loading:", model_name)
    print("Path:", model_path)

    if not model_path.exists():

        print("ERROR: Model not found.")

        continue

    model, class_names, image_size = load_model(
        model_path
    )

    loaded_models[model_name] = (
        model,
        class_names
    )


# ============================================================
# TEST EACH IMAGE
# ============================================================

for image_label, image_path in IMAGES:

    print()
    print()
    print("=" * 75)
    print(image_label)
    print("=" * 75)

    print()
    print("Image:", image_path.name)
    print("Ground-truth folder:", image_path.parent.name)

    if not image_path.exists():

        print()
        print("ERROR: Image not found.")

        continue

    for model_name, data in loaded_models.items():

        model, class_names = data

        predicted_class, confidence, probabilities = predict(
            model,
            class_names,
            image_path
        )

        print()
        print("-" * 75)
        print(model_name)
        print("-" * 75)

        print()
        print("Prediction:")
        print(predicted_class)

        print()
        print(
            f"Confidence: {confidence:.2f}%"
        )

        print()
        print("All probabilities:")

        for index, class_name in enumerate(
            class_names
        ):

            probability = (
                probabilities[0][index].item()
                * 100
            )

            print(
                f"{class_name:20} : "
                f"{probability:.2f}%"
            )


print()
print()
print("=" * 75)
print("COMPARISON COMPLETED")
print("=" * 75)
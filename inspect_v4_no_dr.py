from pathlib import Path
import torch
from torch import nn
from torchvision import models, transforms
from PIL import Image

MODEL_PATH = Path("dr_model/dr_model_v4.pth")
CLASS_NAMES = ["Mild", "Moderate", "No_DR", "Proliferate_DR", "Severe"]

IMAGE_NAMES = [
    "7fdb177b8f7d.png",
    "af6a1508cd95.png",
    "d74ccc796517.png",
    "d911dd40c63b.png",
]

device = torch.device("cpu")
checkpoint = torch.load(
    MODEL_PATH, map_location=device, weights_only=True
)

model = models.resnet18(weights=None)
model.fc = nn.Linear(model.fc.in_features, len(CLASS_NAMES))
model.load_state_dict(checkpoint["model_state_dict"])
model.eval()

transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])

for name in IMAGE_NAMES:
    path = Path("dataset_split/test/No_DR") / name
    if not path.is_file():
        print("Missing image:", path)
        continue

    image = Image.open(path).convert("RGB")
    tensor = transform(image).unsqueeze(0)

    with torch.no_grad():
        probabilities = torch.softmax(model(tensor)[0], dim=0)

    print("\nImage:", name)
    for index in torch.argsort(probabilities, descending=True):
        print(
            f"  {CLASS_NAMES[index]:18} "
            f"{probabilities[index].item() * 100:.2f}%"
        )

from pathlib import Path
import ast

root = Path(".")
checks = []

def check(label, condition, detail=""):
    status = "PASS" if condition else "CHECK"
    checks.append((status, label, detail))
    print(f"[{status}] {label}" + (f" — {detail}" if detail else ""))

# Core application files
for name in [
    "backend/main.py",
    "backend/database.py",
    "backend/models.py",
    "backend/schemas.py",
]:
    check(name, Path(name).is_file())

# Frontend pages
for name in [
    "index.html", "login.html", "register.html", "dashboard.html",
    "profile.html", "monitoring.html", "dr_detection.html",
    "ai_doctor.html", "chatbot.html",
]:
    check(f"frontend/{name}", (Path("frontend") / name).is_file())

# Models
for name in [
    "dr_model.pth",
    "dr_model_original_backup.pth",
    "dr_model_v4.pth",
]:
    p = Path("dr_model") / name
    check(f"dr_model/{name}", p.is_file(),
          f"{p.stat().st_size:,} bytes" if p.is_file() else "Missing")

# Syntax check without importing or executing the app
for name in ["backend/main.py", "backend/database.py",
             "backend/models.py", "backend/schemas.py"]:
    p = Path(name)
    if p.is_file():
        try:
            ast.parse(p.read_text(encoding="utf-8-sig"))
            check(f"Python syntax: {name}", True)
        except Exception as e:
            check(f"Python syntax: {name}", False, str(e))

print("\nCHECKS:", sum(s == "PASS" for s, _, _ in checks),
      "passed;", sum(s == "CHECK" for s, _, _ in checks),
      "need attention")
print("No application code or model checkpoints were modified.")

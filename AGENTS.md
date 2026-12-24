# AGENTS.md — Diabetes AI Care

FastAPI backend + no-build static HTML frontend for a diabetes care app. Three loosely coupled
features: **diabetic-retinopathy (DR) detection** (ResNet18), **AI Doctor / meal ideas**
(local Ollama), and **care tracking** (glucose, meals, water, medication/appointment reminders
with web push + Windows toast).

There is no README, no requirements.txt, no CI, no lint/typecheck config, and no test suite.
This file is the map.

## Run it

```
venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
```

- **Must run from the repo root** — CWD matters: `backend/database.py` opens
  `sqlite:///./database/diabetes.db` relative to CWD, and `backend/main.py` serves pages with
  relative `FileResponse("frontend/index.html")`.
- `backend/` has **no `__init__.py`**; `from backend.database import ...` resolves only because the
  repo root is on `sys.path`. Don't add package-install steps or relative imports.
- The venv (Python 3.13) is pre-built with every dependency: fastapi, uvicorn, torch 2.14,
  torchvision, sqlalchemy, passlib/bcrypt, pywebpush, winotify, scikit-learn, pillow, numpy.
  No requirements file exists — check `venv\Lib\site-packages` before assuming a package is available.
- The app is **Windows-bound**: `backend/main.py` imports `winotify` at module top for toasts.
- Frontend calls relative `fetch("/api/...")` and there is **no CORS middleware** — serve pages
  through FastAPI, never cross-origin.
- AI features need Ollama running with `gemma3:4b` pulled
  (`http://127.0.0.1:11434/api/chat`, `backend/main.py:1359`, `backend/nutrition.py:194`).
  Without it `/api/ai-doctor` and `/api/meal-ideas` return 500.

## Verify changes (no test suite)

- `venv\Scripts\python.exe project_quick_check.py` — file presence + `ast.parse` check, no import.
  It always reports one `CHECK` for `frontend/chatbot.html`; that page no longer exists, so that
  line is expected, not a regression.
- `venv\Scripts\python.exe -c "import backend.main"` — real import (loads torch + the 45 MB
  checkpoint and prints a model banner).
- Model changes: `evaluate_original_on_aptos.py`, `evaluate_v3_on_aptos.py`,
  `evaluate_v4_on_aptos.py` write JSON reports into `dr_model/`.
- **Not a git repo** — no undo. Back up anything before overwriting (see `dr_model/*_backup.pth`
  and `frontend/monitoring.backup.html`; they are the only history).

## Layout

| Path | Role |
| --- | --- |
| `backend/main.py` | ~1870 lines: all page routes, DR inference, AI Doctor, reminders, push. The entrypoint. |
| `backend/models.py` | SQLAlchemy models (live). `backend/models_before_glucose.py` is a dead snapshot. |
| `backend/schemas.py` | Pydantic request bodies. |
| `backend/database.py` | Engine/Session/Base + `add_user_profile_columns()` (manual ALTERs). |
| `backend/nutrition.py` | Separate `APIRouter`; owns the `meal_logs` / `water_logs` tables. |
| `backend/main_backup.py`, `backend/main_before_glucose.py` | **Dead snapshots — never edit.** |
| `backend/build_pages.py`, `backend/add_print.py`, `backend/add_pdf.py` | One-shot HTML patchers (see Frontend). |
| `frontend/*.html` | One self-contained page per file. Plain HTML/CSS/JS, no bundler. |
| `train_dr_model*.py`, `evaluate_*.py`, `compare_*.py`, `predict_dr*.py`, `inspect_v4*.py` | Standalone ML scripts, run individually from the repo root. |
| `simulator/sensor_simulator.py` | `python simulator/sensor_simulator.py <user_id>` POSTs synthetic vitals to `http://127.0.0.1:8000/api/health-data` every 5 s. |

## Database

- `database/diabetes.db` is a committed, **live** SQLite file with hashed passwords and health
  data. Back it up before schema work; don't reseed it.
- No migrations. `Base.metadata.create_all` runs at import (`backend/main.py:52`), and
  `backend/nutrition.py:46` creates its own two tables at import. New columns need a manual
  `ALTER TABLE` in `add_user_profile_columns()` (`backend/database.py:19`) **in addition to**
  updating `backend/models.py`.
- Auth is email + bcrypt password only — **no session/token**. The frontend keeps `user_id` in
  localStorage and sends it with every request, and **no endpoint verifies identity**. Don't assume
  any API is protected.
- Glucose rows carry `source` = `"manual"` | `"simulated"`; the simulator writes `"simulated"`.

## Frontend conventions

- One HTML file per page; the sidebar, header and i18n blocks are **copy-pasted across pages, not
  shared**. Adding a page or nav entry means editing the sidebar in *every* HTML file.
- i18n per page: `const LANGS=[["en","English"],["hi",...],["kn",...],["ta",...],["te",...],["ml",...]]`,
  a `/* =================== END LANGUAGE =================== */` marker, and `const PAGE="..."`.
  Language persists in `localStorage["lang"]`. localStorage keys in use: `user_id`, `userId`,
  `user_name`, `lang`.
- `backend/build_pages.py` split the Reminders card out of `monitoring.html` into
  `medications-appointments.html`; `backend/add_print.py` injected the print/PDF stylesheet.
  Both **rewrite files in place**, back up first, and exit if the patch is already applied —
  they are one-shot migrations, not idempotent generators. Re-run only deliberately and re-read
  the page afterwards.
- `frontend/monitoring.backup.html` and `frontend/monitoring_before_notification_fix.html` are
  backups, not served.
- Push uses `navigator.serviceWorker.register("/sw.js")`, and `/sw.js` is served from the **inline
  `SW_JS` string in `backend/main.py:394`**. The `frontend/sw.js` and `frontend/service-worker.js`
  files are not what the browser runs — edit the inline constant.

## DR model

- **The API serves `dr_model/dr_model.pth`** (`backend/main.py:667`) — the original model, ~79.1%
  test accuracy (`dr_model/original_aptos_evaluation.json`).
- `dr_model/dr_model_v4.pth` (APTOS+V3 combined, 92.0% acc / 87.9 macro-F1,
  `dr_model/v4_aptos_evaluation.json`) **exists but is not wired into the API**. Switching means
  editing `DR_MODEL_PATH` deliberately — don't silently overwrite `dr_model.pth`.
- Checkpoint = dict with `model_state_dict`, `class_names`, `image_size` (+ metrics metadata).
  The API rebuilds `models.resnet18(weights=None)` and replaces `fc` with
  `nn.Linear(512, len(class_names))`.
- **Class order is fixed**: `["Mild","Moderate","No_DR","Proliferate_DR","Severe"]` (alphabetical,
  from `ImageFolder`) — *not* the order folders are created in `split_dataset.py`. Every eval
  script asserts `checkpoint["class_names"] == dataset.classes`; renaming a class folder silently
  corrupts the label mapping.
- Preprocessing must stay `Resize((224,224))` → `ToTensor` → `Normalize(ImageNet mean/std)`;
  the API reads the size from the checkpoint's `image_size`.
- User-facing label mapping ("No DR", "Proliferative DR") lives in `backend/main.py:934`;
  risk level + recommendation text at `backend/main.py:961`. Keep that clinical wording when
  changing classification output.

## Datasets & training

- `dataset/` = APTOS; class folders are **nested**
  (`dataset/gaussian_filtered_images/gaussian_filtered_images/<class>/`), so scripts locate them
  with `rglob(class_name)` rather than a fixed path. `dataset/train.csv` = APTOS labels
  (`id_code,diagnosis`, 0=No DR … 4=Proliferative).
- `dataset_split/{train,val,test}` = 70/15/15, `random_state=42` (`split_dataset.py`).
- `v3_dataset/{Healthy,Mild DR,Moderate DR,Severe DR,Proliferate DR}` → `v3_dataset_split/{train,val}`
  80/20 (`prepare_v3_dataset.py`); it **refuses to run if `v3_dataset_split` already exists**.
- Training entrypoints and what they overwrite:
  - `train_dr_model.py` → `dr_model/dr_model.pth`
  - `train_dr_model_balanced.py` → `dr_model/dr_model.pth` (**overwrites the served model**)
  - `train_dr_model_v2.py` → `dr_model/dr_model_v2.pth`
  - `train_dr_model_v3.py` → `dr_model/dr_model_v3.pth` (V3 data only)
  - `train_dr_model_v4.py` → `dr_model/dr_model_v4.pth` (APTOS + V3 combined)
- `check_v4_test_leakage.py` hashes the APTOS test split against the V3 data — **run it before
  quoting any V4 metric**. (`backend/check_v4_test_leakage.py` is a near-duplicate of the root copy.)
- All training/eval use `num_workers=0`, auto-CUDA if available, and are slow.

## Reminders & notifications

- A daemon thread starts on app startup (`backend/main.py:60`) and polls every 15 s
  (`reminder_scheduler_loop`), sending web push + a Windows toast for due reminders.
- Duplicate suppression is `ReminderNotificationLog` keyed by `(reminder_id, scheduled_for)`;
  a recurring reminder only advances to its next occurrence **after a successful delivery**, so a
  failed push is retried on the next tick.
- A push subscription that returns HTTP 410 is deleted automatically.
- VAPID keys are committed at `backend/vapid_private.pem` / `backend/vapid_public.txt`
  (`sub` claim is `mailto:test@gmail.com`). Push permission requires the page be served from
  `http://127.0.0.1:8000` (or HTTPS).

## Secrets & sensitive files

- `.env` holds a live `OPENAI_API_KEY` that **no code reads** (the AI runs on local Ollama).
  Treat it as compromised: never copy it into code, docs, or prompts; rotate/remove it before
  sharing this folder.
- `database/diabetes.db` (password hashes + health records) and `backend/vapid_private.pem` are
  also committed sensitive material — don't paste contents into issues, logs, or model prompts.

## House style

- `backend/main.py` is deliberately verbose: one argument per line, multi-line calls, blank lines
  between logical blocks. Match that file's style when editing it. The root ML scripts use normal
  compact Python.
- Root scripts print progress and end with a note that app files/checkpoints were not modified;
  they are meant to be run one at a time from the repo root.
- Keep the disclaimer text ("prototype", "SIMULATED — NOT A REAL MEASUREMENT", "consult a
  qualified eye-care professional") intact in user-facing strings — this is a prototype app and
  the wording is deliberate.

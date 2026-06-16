# Petty Cash Receipt-to-Claim Assistant for Accounting Students

Working prototype for the WID3013 Practical Computer Vision Skill Assignment.

This repository helps users turn petty cash receipts and vouchers into structured claim data for human review. It is not an approval system.

## What this project does

The current system includes multiple runnable surfaces that share the same CV extraction core:

- Core Telegram assistant in `bot.py` (receipt workflow + voucher matching)
- Hermes bridge script in `hermes_bridge.py` (JSON output for external orchestration)
- Optional gateway Telegram bot in `pettycash_gateway.py` (voucher+receipt pair check + PNG report card)
- Local demo script in `demo_process.py`
- File watcher utility in `watcher.py` (Hermes cache integration)

Core pipeline capabilities:

- OpenCV preprocessing (grayscale, denoise, CLAHE, threshold)
- image quality checks (blur, brightness, contrast, resolution/crop warnings)
- OCR via Tesseract (optional EasyOCR engine class exists)
- rule-based receipt field extraction
- voucher amount extraction and receipt-voucher matching
- optional LLM refinement and dashboard insights
- CSV export, chart generation, HTML dashboard output
- optional PNG report card generation (gateway flow)

## Assignment relevance

This prototype demonstrates practical CV skill design for non-technical accounting users:

- image intake via Telegram
- deterministic CV + OCR pipeline first
- explainable field extraction and missing-field flags
- review-first output (never auto-approves claims)
- export-ready outputs for class/report workflows

## Extracted claim fields

- merchant/payee
- receipt/voucher number
- date
- total amount (RM/MYR)
- tax/SST (if visible)
- payment method
- category and description/purpose
- confidence and field completeness
- missing fields and notes

Malaysia-oriented heuristics are included (RM/MYR, Malay receipt keywords, local category mapping).

## Requirements

- Python 3.10+
- Tesseract OCR binary installed on host machine
- Dependencies from `requirements.txt`

### Python dependencies in `requirements.txt`

- `python-telegram-bot>=21.0`
- `opencv-python>=4.9.0`
- `pytesseract>=0.3.10`
- `pandas>=2.0.0`
- `matplotlib>=3.8.0`
- `pydantic>=2.6.0`
- `python-dotenv>=1.0.0`
- `requests>=2.31.0`
- `numpy>=1.26.0`
- `Pillow>=10.0.0`

### Extra runtime modules used by optional scripts

- `httpx` (used in `pettycash_gateway.py`)
- `watchdog` (used in `watcher.py`)

Install them if you plan to run those scripts:

```powershell
pip install httpx watchdog
```

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Install Tesseract OCR:

- Windows: install Tesseract (for example UB Mannheim build) and ensure `tesseract.exe` is available
- macOS: `brew install tesseract`
- Ubuntu/Debian: `sudo apt-get install tesseract-ocr`

If needed, set explicit path in `.env`:

```env
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

## Environment variables

### Core assistant (`bot.py`)

```env
TELEGRAM_BOT_TOKEN=
OCR_ENGINE=tesseract
TESSERACT_CMD=
LLM_PROVIDER=mock
ILMU_API_KEY=
ILMU_BASE_URL=
ILMU_CHAT_COMPLETIONS_URL=
ILMU_MODEL=
OPENAI_COMPATIBLE_API_KEY=
OPENAI_COMPATIBLE_BASE_URL=
OPENAI_COMPATIBLE_MODEL=
TEMP_DIR=temp
RETAIN_RECEIPTS=false
SIGNATURE_CHECK_ENABLED=false
```

### Gateway bot (`pettycash_gateway.py`)

```env
GATEWAY_BOT_TOKEN=
GATEWAY_OPENROUTER_KEY=
GATEWAY_ALLOWED_USERS=
```

`GATEWAY_ALLOWED_USERS` is a comma-separated list of Telegram user IDs (optional access control).

## Run modes

## 1) Core Telegram assistant

```powershell
python bot.py
```

Main commands:

- `/start`
- `/help`
- `/float <amount>`
- `/summary`
- `/dashboard`
- `/export`
- `/check`
- `/claim`
- `/voucher <amount>`
- `/voucher_image`
- `/reset`

Typical flow:

1. Send receipt image.
2. Read verdict card and status reasons.
3. Optionally match voucher with `/voucher <amount>` or `/voucher_image`.
4. Use `/check` then `/claim` or `/export`.

## 2) Local demo

```powershell
python -m demo_process samples/sample_receipt.jpg
```

Outputs are written to `temp/demo/`.

## 3) Hermes bridge (JSON contract)

```powershell
python hermes_bridge.py <image_path>
```

Returns structured JSON with CV metadata, extracted fields, confidence, readiness, and status.

## 4) Gateway bot (pair check + PNG report card)

```powershell
pip install httpx watchdog
python pettycash_gateway.py
```

Supports:

- voucher then receipt step-by-step
- sending two photos as an album
- pair match report + PNG report card + optional Hermes recommendation text

## 5) Watcher utility

```powershell
pip install watchdog
python watcher.py
```

Watches Hermes cache folder for new images and writes latest bridge JSON output.

## Output artifacts

Depending on flow, the system can generate:

- Telegram verdict cards
- annotated OCR image
- CSV claim export
- category spending chart (PNG)
- standalone dashboard HTML
- per-receipt JSON result files
- PNG report card (gateway path)

Common output folders:

- `temp/sessions/<chat_id>/images/`
- `temp/sessions/<chat_id>/outputs/`
- `temp/demo/`
- `temp/hermes_output/`
- `temp/telegram_input/`

## Project structure

```text
.
├── bot.py
├── config.py
├── demo_process.py
├── hermes_bridge.py
├── pettycash_gateway.py
├── processor.py
├── report_card.py
├── session_store.py
├── watcher.py
├── cv/
├── extraction/
├── ocr/
├── reports/
├── skills/
└── temp/
```

## Human review boundary

This assistant prepares claim data and review guidance. It does not approve, reject, or certify claims.

## Known limitations

- OCR is sensitive to blur, glare, crop, skew, and low-light images.
- Signature check is a simple ink-density heuristic, not identity verification.
- Voucher/receipt auto-classification in gateway flow is heuristic.
- Session data is in-memory plus temp files (no persistent DB).
- No formal automated test suite or CI pipeline yet.

## Suggested next improvements

- Add tests for extraction, status logic, and report generation.
- Add deskew/perspective correction before OCR.
- Pin optional dependencies (`httpx`, `watchdog`) in project dependency files.
- Add sample `.env` entries for gateway mode.

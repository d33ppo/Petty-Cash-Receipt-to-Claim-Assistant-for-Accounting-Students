# Petty Cash Receipt-to-Claim Assistant for Accounting Students

Working prototype for the WID3013 Practical Computer Vision Skill Assignment.

This project is a Telegram-first assistant that helps accounting students and junior petty cash users turn receipt or voucher photos into structured claim rows for human review. It is not a claim approval system.

## Assignment relevance

The prototype demonstrates a practical computer vision skill for non-technical users:

- receipt image upload through Telegram
- OpenCV preprocessing for OCR
- blur, brightness, contrast, and resolution checks
- OCR text extraction through a modular OCR engine
- rule-based accounting field extraction
- optional LLM cleanup/classification after OCR exists
- AI-generated category reasons, review checklists, student explanations, and purpose suggestions
- CSV export and category spending chart generation
- HTML dashboard export with diagrams and plain-language insights
- OpenClaw/Hermes-style skill description in `skills/petty-cash-receipt-assistant/SKILL.md`

## What it extracts

- merchant/payee name
- receipt or voucher number
- date
- total amount in RM/MYR
- tax, SST, service tax, or cukai if visible
- payment method
- description/purpose
- expense category
- confidence level
- missing fields and review notes

Malaysia-specific defaults include RM/MYR currency, Malay receipt keywords such as `Resit`, `Jumlah`, `Tunai`, and expense categories such as Stationery, Printing & Photocopy, Refreshment, Transport / Grab / Parking, Office Supplies, Event Materials, Meals, and Miscellaneous.

## Setup

Create and activate a virtual environment:

```powershell
cd petty-cash-assistant
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Install the Tesseract OCR desktop binary:

- Windows: install from the UB Mannheim Tesseract build, then make sure `tesseract.exe` is on PATH.
- macOS: `brew install tesseract`
- Ubuntu/Debian: `sudo apt-get install tesseract-ocr`

The Python package `pytesseract` is only a wrapper. The external Tesseract binary is still required for OCR.

`OCR_ENGINE=tesseract` is the default. On Windows, the app auto-detects `C:\Program Files\Tesseract-OCR\tesseract.exe`. If your install is somewhere else, set `TESSERACT_CMD` in `.env`, for example:

```env
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

The code also has an `easyocr` engine class, but EasyOCR is not installed by default because it is heavier and can download model files on first use.

## Telegram bot token

1. Open Telegram and search for `@BotFather`.
2. Send `/newbot`.
3. Follow the prompts to choose a bot name and username.
4. Copy the bot token.
5. Create `.env` from the example:

```powershell
Copy-Item .env.example .env
```

6. Put the token in `.env`:

```env
TELEGRAM_BOT_TOKEN=123456:your_bot_token_here
OCR_ENGINE=tesseract
TESSERACT_CMD=
LLM_PROVIDER=mock
```

## LLM configuration

The basic demo runs without a paid API because `LLM_PROVIDER=mock` uses rule-based extraction only.

Supported provider values:

- `mock`: no network call; rule-based extraction only
- `ilmu`: uses `ILMU_API_KEY`, `ILMU_BASE_URL`, and `ILMU_MODEL`
- `openai_compatible`: uses `OPENAI_COMPATIBLE_API_KEY`, `OPENAI_COMPATIBLE_BASE_URL`, and `OPENAI_COMPATIBLE_MODEL`

For ILMU, set:

```env
LLM_PROVIDER=ilmu
ILMU_API_KEY=your_key_here
ILMU_BASE_URL=https://api.ilmu.ai/v1
ILMU_MODEL=nemo-super
```

The client calls `ILMU_BASE_URL + /chat/completions` by default, so the example above posts to `https://api.ilmu.ai/v1/chat/completions`. If ILMU gives you a different exact route, set `ILMU_CHAT_COMPLETIONS_URL=` and it will override the derived route.

Where ILMU is used:

- after OCR text exists, to refine/clean extracted claim fields
- to explain why a category was chosen
- to suggest a clearer claim purpose/description
- to produce a human review checklist for each receipt
- to write plain-language dashboard insights for non-technical users

ILMU is not used as the only computer vision component. OpenCV preprocessing and Tesseract OCR still happen first.

## Run the Telegram bot

```powershell
python bot.py
```

Open your Telegram bot and try:

1. `/start`
2. Send one receipt image.
3. Send another receipt image.
4. `/summary`
5. `/dashboard`
6. `/export`
7. `/reset`

Telegram commands:

- `/start`: explain the assistant and workflow
- `/help`: show help
- `/summary`: quick text summary with totals, category breakdown, missing fields, and chart image
- `/dashboard`: send a standalone HTML dashboard with diagrams, review status, receipt table, and non-technical insights
- `/export`: send CSV claim table
- `/reset`: clear the current session

## Local demo without Telegram

Run:

```powershell
python -m demo_process samples/sample_receipt.jpg
```

If `samples/sample_receipt.jpg` does not exist, the demo script creates a synthetic receipt image and processes it. Outputs are written under `temp/demo/`.

## Sample Telegram output

```text
Receipt processed ✅

Merchant/Payee: KEDAI ALAT TULIS MAJU
Date: 19/05/2026
Total: RM 35.48
Tax/SST: RM 1.98
Category: Stationery
Quality: Good
Confidence: High

Missing or uncertain fields:
- None

Suggested claim row:
Date | Merchant/Payee | Description | Category | Amount (RM) | Tax/SST | Notes
19/05/2026 | KEDAI ALAT TULIS MAJU | Stationery claim from KEDAI ALAT TULIS MAJU | Stationery | 35.48 | 1.98 | Prepared for human review
```

## Folder structure

```text
petty-cash-assistant/
  README.md
  .env.example
  requirements.txt
  bot.py
  config.py
  processor.py
  session_store.py
  demo_process.py
  cv/
    preprocess.py
    quality.py
    annotate.py
  ocr/
    engine.py
  extraction/
    rule_based.py
    llm_client.py
    schema.py
    categorizer.py
  reports/
    export_csv.py
    charts.py
    dashboard.py
  skills/
    petty-cash-receipt-assistant/
      SKILL.md
  samples/
    README.md
```

## Limitations

- OCR quality depends heavily on the receipt photo and the installed Tesseract binary.
- Handwritten receipts, crumpled receipts, glare, shadows, and cropped totals may need manual correction.
- The assistant prepares claim data only. It must not approve, reject, or certify a claim.
- The rule-based extraction is intentionally simple and may mark fields as `Needs review`.
- ILMU endpoint details must be supplied through environment variables when available.

## Future work

- Add PaddleOCR or EasyOCR as a selectable OCR backend.
- Add receipt deskewing and perspective correction.
- Add a manual correction step in Telegram.
- Add persistent storage only when explicit consent/configuration is provided.
- Add better Malaysian vendor/category examples from real class data.
- Add spreadsheet template export for petty cash claim forms.

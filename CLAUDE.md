# CLAUDE.md

## 1. Project Overview

**Project name:** Petty Cash Receipt-to-Claim Assistant for Accounting Students

**Purpose:** A computer-vision-assisted petty cash review prototype that helps users extract structured claim data from receipt and voucher images for human review.

**Primary goal:** Reduce manual transcription for petty cash claim preparation while preserving a strict human-review boundary.

**Secondary goal:** Demonstrate a practical WID3013-style CV workflow that combines OpenCV preprocessing, OCR, rule-based extraction, optional LLM guidance, and report outputs.

**Current architecture:**
- Core Telegram claim assistant in `bot.py` (receipt-first flow with optional voucher matching).
- Hermes bridge script in `hermes_bridge.py` to expose pipeline results as JSON for external orchestration.
- Separate Telegram gateway in `pettycash_gateway.py` for voucher+receipt pair checking and PNG report cards.
- Shared pipeline and models in `processor.py`, `extraction/`, `cv/`, `ocr/`, and `reports/`.

**High-level data flow (core bot path):**
1. User sends a receipt image in Telegram.
2. The app stores the file under a per-chat session folder.
3. OpenCV evaluates quality and preprocesses the image for OCR.
4. OCR extracts text and bounding boxes.
5. Rule-based extraction builds a `ReceiptClaim`.
6. Optional LLM refinement adds guidance fields.
7. Status logic computes `Ready to Submit` vs `Needs Review`.
8. The app returns a verdict card, optional annotated image, and supports CSV/chart/dashboard exports.

**Voucher flow variants:**
- `/voucher <amount>` compares a typed voucher amount with the latest (or replied) receipt.
- `/voucher_image` sets the bot to expect a voucher photo; voucher OCR amount is extracted and compared with receipt total.

## 2. Tech Stack

**Language:** Python 3

**Runtime / app surface:**
- Telegram bot via `python-telegram-bot` (`bot.py`)
- Optional second Telegram gateway bot (`pettycash_gateway.py`)
- Local CLI demo (`demo_process.py`)
- File-watcher trigger script (`watcher.py`)

**Computer vision / imaging:**
- OpenCV (`opencv-python`)
- NumPy
- Pillow

**OCR:**
- `pytesseract` wrapper for Tesseract OCR
- Optional `easyocr` support in code path

**Extraction / modeling:**
- Pydantic v2 models
- Regex-based rule extraction
- Voucher-specific extraction and document-type heuristic checks
- Status computation for submission readiness

**LLM / network:**
- `requests` in extraction LLM client
- `httpx` used by `pettycash_gateway.py` (OpenRouter call)
- Provider abstraction: `mock`, `ilmu`, `openai_compatible`

**Reporting / export:**
- `pandas` for CSV export
- `matplotlib` for chart output
- Standalone HTML dashboard generator
- PNG report card generator via Pillow (`report_card.py`)

**Storage:**
- No database
- In-memory session tracking
- On-disk artifacts in `temp/`

## 3. Project Structure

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
├── README.md
├── requirements.txt
├── cv/
│   ├── annotate.py
│   ├── layout_check.py
│   ├── preprocess.py
│   └── quality.py
├── extraction/
│   ├── categorizer.py
│   ├── llm_client.py
│   ├── rule_based.py
│   ├── schema.py
│   ├── status.py
│   └── voucher.py
├── ocr/
│   └── engine.py
├── reports/
│   ├── charts.py
│   ├── dashboard.py
│   └── export_csv.py
├── samples/
├── skills/
└── temp/
```

## 4. Core Modules and Components

### `bot.py`
Primary Telegram orchestration layer.

Responsibilities:
- Registers commands: `/start`, `/help`, `/float`, `/summary`, `/dashboard`, `/export`, `/check`, `/claim`, `/reset`, `/voucher`, `/voucher_image`.
- Accepts image uploads (photos and image documents).
- Processes receipts via `process_receipt_image()`.
- Supports voucher validation using typed amount or voucher image OCR.
- Computes and displays readiness/status and voucher match info.
- Sends annotated images and export outputs.

Notable behavior:
- Maintains per-chat message-to-receipt links for reply-based voucher checks.
- Tracks starting petty cash float and remaining balance.
- Enforces human-review-only framing in user responses.

### `processor.py`
Shared pipeline entrypoint.

Responsibilities:
- Loads image and resizes for quality analysis.
- Runs quality checks.
- Optionally runs signature-region heuristic (`SIGNATURE_CHECK_ENABLED`).
- Preprocesses image for OCR and executes OCR engine.
- Applies rule-based extraction and optional LLM refinement.
- Annotates OCR regions.
- Computes claim status via `compute_claim_status()`.
- Writes result JSON artifact.

Functions:
- `process_receipt_image(...) -> ProcessedReceipt`
- `process_voucher_image(...) -> dict`

### `session_store.py`
In-memory session and filesystem layout manager.

Responsibilities:
- Tracks chat sessions and receipt lists.
- Stores starting float, voucher amounts, and expected-voucher state.
- Maps Telegram message IDs to receipt indices.
- Provides session insights (category counts, duplicate dates, missing field count, top category).

Session layout:
- `temp/sessions/<chat_id>/images/`
- `temp/sessions/<chat_id>/outputs/`

### `config.py`
Environment loader into immutable `Settings` dataclass.

Includes:
- OCR and LLM provider settings
- temp/retention settings
- signature check toggle (`signature_check_enabled`)

### `cv/layout_check.py`
Document layout heuristic helper.

Responsibilities:
- Checks likely signature region ink density.
- Returns `signature_present` and `ink_ratio`.
- Used for field-completeness readiness, not identity verification.

### `extraction/status.py`
Status and reason computation.

Responsibilities:
- Returns `{status, reasons, voucher_result}`.
- Flags missing fields, low confidence, quality warnings, voucher/receipt mismatch, and missing signature evidence.

### `extraction/voucher.py`
Voucher-specific heuristics.

Responsibilities:
- Extracts voucher amount from OCR text.
- Conservative check for misclassified document type (`looks_like_receipt_not_voucher`).

### `hermes_bridge.py`
CLI bridge for external tools (Hermes) to run the receipt pipeline and receive JSON.

Responsibilities:
- Runs `process_receipt_image()`.
- Returns normalized JSON with CV processing details, extracted fields, confidence, status, and paths.

Usage:
- `python hermes_bridge.py <image_path>`

### `pettycash_gateway.py`
Alternative Telegram gateway bot for voucher+receipt pair workflow.

Responsibilities:
- Runs CV pipeline via subprocess call to `hermes_bridge.py`.
- Supports both sequential flow and 2-image album flow.
- Auto-classifies image as voucher/receipt.
- Builds pair-check report and blocking issues.
- Generates and sends PNG report cards.
- Calls OpenRouter (Gemma model) for simple recommendation text.
- Exports session CSV.

### `report_card.py`
Pillow-based PNG report renderer.

Responsibilities:
- Renders compact visual claim check report card.
- Draws status icons using vector shapes to avoid missing glyph issues.
- Shows voucher and receipt field checks, amount comparison, and next steps.

### `watcher.py`
Filesystem watcher utility.

Responsibilities:
- Watches local Hermes image cache folder for new images.
- Runs `hermes_bridge.py` per new image.
- Writes latest JSON result to cache output file.

## 5. Key Patterns

- Deterministic extraction first, optional AI refinement second.
- Human-review-first: no automatic approval action.
- Graceful degradation for OCR/LLM failures.
- Typed contracts (`ReceiptClaim`, `ProcessedReceipt`, `QualityReport`) across modules.
- Reusable pipeline consumed by multiple surfaces (Telegram bot, gateway, bridge, demo).

## 6. Use Cases

### Receipt extraction and claim preparation
User sends a receipt image and receives extracted fields plus readiness and review reasons.

### Voucher amount matching
User compares voucher amount against receipt amount:
- typed flow (`/voucher <amount>`)
- voucher photo flow (`/voucher_image` then image)

### Batch session review
User runs `/summary` and `/check` for totals, risk flags, and go/no-go status.

### Submission packet generation
User runs `/claim` for CSV + category chart + HTML dashboard.

### Hermes integration flow
External process sends image to `hermes_bridge.py` and consumes structured JSON output.

### Pair-check visual report
Gateway bot generates PNG report card for voucher+receipt verification.

## 7. Interfaces

### Core Telegram bot (`bot.py`)
Commands:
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

Media:
- Photo or image document input.

### Gateway Telegram bot (`pettycash_gateway.py`)
Commands:
- `/start`
- `/check`
- `/claim`
- `/summary`
- `/export`
- `/float <amount>`
- `/reset`

Media:
- Voucher-first sequential images or two-image album.

### CLI interfaces
- `python -m demo_process <image_path>`
- `python hermes_bridge.py <image_path>`
- `python watcher.py`

### Output formats
- Telegram text verdicts
- Annotated images
- CSV export
- Category chart PNG
- HTML dashboard
- JSON result artifacts
- PNG report cards (gateway path)

## 8. Data Models

Defined in `extraction/schema.py`.

### `OCRBox`
- `text: str`
- `confidence: float`
- `left: int`
- `top: int`
- `width: int`
- `height: int`

### `QualityReport`
- `label: str`
- `blur_score: float`
- `brightness: float`
- `contrast: float`
- `warnings: list[str]`

### `ReceiptClaim`
Core extracted claim fields and AI guidance fields.

Important fields:
- `merchant`, `receipt_no`, `date`
- `amount_myr`, `tax_myr`
- `payment_method`, `description`, `category`
- `confidence`, `field_confidence`, `missing_fields`, `notes`
- `ai_category_reason`, `ai_review_checklist`, `ai_student_explanation`, `ai_suggested_purpose`, `ai_risk_flags`
- `source_file`, `ocr_text`

Helper methods:
- `readiness_score(quality_warnings)`
- `readiness_label(score)`
- `amount_display()`
- `tax_display()`
- `csv_row()`

### `ProcessedReceipt`
- `claim: ReceiptClaim`
- `quality: QualityReport`
- `original_image_path: Optional[str]`
- `annotated_image_path: Optional[str]`
- `preprocessed_image_path: Optional[str]`
- `created_at: str`
- `status: Optional[dict[str, Any]]`

### `DashboardInsights`
- `batch_summary`
- `student_learning_note`
- `action_items`
- `spending_observations`
- `review_warnings`
- `source`

## 9. Configuration

Loaded by `config.py` from `.env`.

### Core environment variables
- `TELEGRAM_BOT_TOKEN`
- `OCR_ENGINE` (`tesseract` or `easyocr`)
- `TESSERACT_CMD`
- `LLM_PROVIDER` (`mock`, `ilmu`, `openai_compatible`)
- `ILMU_API_KEY`
- `ILMU_BASE_URL`
- `ILMU_CHAT_COMPLETIONS_URL`
- `ILMU_MODEL`
- `OPENAI_COMPATIBLE_API_KEY`
- `OPENAI_COMPATIBLE_BASE_URL`
- `OPENAI_COMPATIBLE_MODEL`
- `TEMP_DIR` (default `temp`)
- `RETAIN_RECEIPTS` (boolean-like)
- `SIGNATURE_CHECK_ENABLED` (boolean-like)

### Gateway-specific environment variables (`pettycash_gateway.py`)
- `GATEWAY_BOT_TOKEN`
- `GATEWAY_OPENROUTER_KEY`
- `GATEWAY_ALLOWED_USERS` (comma-separated Telegram user IDs)

## 10. Common Workflows

### Run core Telegram assistant
1. Create/activate virtual environment.
2. Install dependencies.
3. Install Tesseract OCR on host.
4. Configure `.env` with `TELEGRAM_BOT_TOKEN` and optional OCR/LLM flags.
5. Run `python bot.py`.

### Run local demo
1. Run `python -m demo_process samples/sample_receipt.jpg`.
2. Check outputs under `temp/demo/`.

### Run Hermes bridge manually
1. Provide image path.
2. Run `python hermes_bridge.py <image_path>`.
3. Consume JSON from stdout.

### Run gateway bot
1. Set `GATEWAY_BOT_TOKEN` (and optional OpenRouter/user restrictions).
2. Run `python pettycash_gateway.py`.

### Run cache watcher
1. Ensure Hermes cache path and project paths are valid for your machine.
2. Run `python watcher.py`.
3. New images trigger bridge execution and JSON output refresh.

## 11. Dependencies

### In `requirements.txt`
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

### Used by code but not listed in `requirements.txt`
- `httpx` (used in `pettycash_gateway.py`)
- `watchdog` (used in `watcher.py`)

### External dependency
- Tesseract OCR binary installed on host machine.

## 12. Error Handling

- OCR failures are captured as claim notes and do not hard-fail the whole receipt flow.
- Empty OCR text produces review guidance instead of silent success.
- Voucher image path includes explicit fallback instructions when amount is not detected.
- Status reasons explain why a claim is not ready.
- Chart generation returns `None` if no amount data exists.
- Dashboard insight generation falls back when LLM is unavailable.
- Gateway and bridge paths return explicit error payloads/messages for subprocess and parsing failures.

## 13. Testing Strategy

No dedicated automated test suite is present.

Practical validation currently used:
- Run `python bot.py` with test bot token.
- Run `python -m demo_process samples/sample_receipt.jpg`.
- Run `python hermes_bridge.py <image_path>` to verify JSON output contract.
- Run `python pettycash_gateway.py` and test voucher+receipt pair flow.
- Inspect artifacts under `temp/`.

High-value future tests:
- `extraction/rule_based.py`
- `extraction/voucher.py`
- `extraction/status.py`
- `cv/layout_check.py`
- `session_store.py` state transitions and mapping
- report generators (`reports/dashboard.py`, `report_card.py`)

## 14. Build and Deployment

- No formal build system or deployment manifests.
- No CI/CD config observed.
- Intended run model is local long-lived Python processes with environment variables set.

Current runnable surfaces:
- `bot.py`
- `pettycash_gateway.py`
- `demo_process.py`
- `hermes_bridge.py`
- `watcher.py`

## 15. Contribution Guidelines

- Keep the human-review boundary explicit.
- Prefer deterministic local extraction as baseline.
- Treat AI outputs as advisory augmentation.
- Keep data contracts aligned across extractor, CSV, dashboard, and user-facing summaries.
- Preserve backward-compatible field names in JSON/CSV when possible.

## 16. Known Limitations

- OCR quality remains sensitive to blur, glare, skew, crop, and low-light conditions.
- Signature check is a simple ink-density heuristic, not signature authenticity verification.
- Voucher/receipt auto-classification in gateway flow is heuristic.
- Some runtime dependencies used by gateway/watcher are not pinned in `requirements.txt`.
- Session data is in-memory and temp-folder based; no persistent database.
- No auth/roles beyond optional gateway allowlist.
- No automated tests/CI at the moment.

## 17. Glossary

- **Petty cash:** Small operational expenses reimbursed via claim workflow.
- **Claim row:** Structured record ready for spreadsheet/accounting entry.
- **Voucher amount match:** Comparison between voucher claimed amount and receipt detected total.
- **Readiness status:** `Ready to Submit` or `Needs Review` computed from extraction, quality, and mismatch checks.
- **Signature check:** Ink-density check on likely signature area in voucher-like layout.
- **Hermes bridge:** Script interface (`hermes_bridge.py`) that exposes pipeline results as JSON.
- **Report card:** PNG visual summary generated by `report_card.py`.

## Repository Notes for LLMs

- Do not invent web APIs, database schemas, or CI pipelines that are not present.
- Keep claims advisory and review-oriented; never imply automated approval authority.
- For behavioral changes, key files include:
  - `bot.py`
  - `processor.py`
  - `extraction/rule_based.py`
  - `extraction/status.py`
  - `extraction/voucher.py`
  - `cv/layout_check.py`
  - `session_store.py`
  - `reports/dashboard.py`
  - `pettycash_gateway.py`
  - `hermes_bridge.py`

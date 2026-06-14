# CLAUDE.md

## 1. Project Overview

**Project name:** Petty Cash Receipt-to-Claim Assistant for Accounting Students

**Purpose:** A Telegram-first prototype that helps accounting students, petty cash custodians, and junior admin staff turn receipt or petty cash voucher images into structured claim rows for human review.

**Primary goal:** Reduce manual transcription work from receipts into claim sheets while keeping a strict human-review boundary. The assistant prepares data, flags uncertainty, and generates CSV, charts, and HTML dashboards, but it does not approve claims.

**Secondary goal:** Demonstrate a practical computer vision workflow for the WID3013 Practical Computer Vision Skill Assignment, combining OpenCV preprocessing, OCR, rule-based extraction, optional LLM cleanup, and reporting.

**High-level flow:**
1. User sends a receipt image in Telegram or runs the local CLI demo.
2. The app stores the file in a session folder.
3. OpenCV preprocesses the image and evaluates image quality.
4. OCR extracts text and bounding boxes.
5. Rule-based extraction pulls date, amount, merchant, payment method, receipt number, and category.
6. Optional LLM refinement adds guidance, explanations, and dashboard insights.
7. The app returns a compact verdict card, annotated image, CSV export, chart, and HTML dashboard.

## 2. Tech Stack

**Language:** Python 3

**Runtime / app surface:**
- Telegram bot via `python-telegram-bot`
- Local CLI demo via `demo_process.py`

**Computer vision / imaging:**
- OpenCV (`opencv-python`)
- NumPy
- Pillow

**OCR:**
- `pytesseract` wrapper for Tesseract OCR
- Optional `easyocr` support in code, but not installed by default

**Extraction / modeling:**
- Pydantic v2 for typed data models
- Regex-based field extraction
- Keyword-based category classification

**LLM / network:**
- `requests`
- Provider abstraction for `mock`, `ilmu`, and `openai_compatible`

**Reporting / export:**
- `pandas` for CSV export
- `matplotlib` for spending charts
- Generated standalone HTML dashboard

**Environment / config:**
- `python-dotenv`
- `.env`-based configuration

**Storage:**
- No database
- In-memory per-chat session tracking
- On-disk temporary session artifacts under `temp/sessions/`

## 3. Project Structure

```text
.
├── bot.py
├── config.py
├── demo_process.py
├── processor.py
├── session_store.py
├── README.md
├── requirements.txt
├── cv/
├── extraction/
├── ocr/
├── reports/
├── samples/
├── skills/
└── temp/
```

**Root files:**
- `bot.py`: Telegram bot entrypoint, command handlers, image intake, response formatting.
- `config.py`: Loads environment settings into a frozen dataclass.
- `processor.py`: End-to-end receipt pipeline from image to `ProcessedReceipt`.
- `session_store.py`: In-memory session registry and per-chat temp directory management.
- `demo_process.py`: CLI entrypoint for local single-image processing.
- `README.md`: User setup, usage, and assignment context.
- `requirements.txt`: Python dependency list.

**`cv/`: image preprocessing and quality analysis**
- `preprocess.py`: image loading, resizing, denoising, CLAHE, adaptive thresholding, saving.
- `quality.py`: blur/brightness/contrast checks and warning generation.
- `annotate.py`: draws OCR bounding boxes on the original image.

**`ocr/`: OCR engine abstraction**
- `engine.py`: Tesseract and EasyOCR adapters plus engine selection.

**`extraction/`: claim parsing and LLM integration**
- `schema.py`: Pydantic models for OCR boxes, quality reports, claims, readiness helpers, field confidence, and dashboard insights.
- `rule_based.py`: regex/date/amount/payment/merchant extraction, field confidence mapping, and confidence logic.
- `categorizer.py`: keyword-to-category mapping.
- `llm_client.py`: provider abstraction, fallback guidance, dashboard insight generation, and JSON-LLM integration.

**`reports/`: exports and visual summaries**
- `export_csv.py`: converts claims to DataFrame and writes CSV.
- `charts.py`: category totals and bar chart generation.
- `dashboard.py`: standalone HTML dashboard rendering.

**`samples/`: demo material**
- `README.md`: sample image guidance and safety note.
- `sample_receipt.jpg`: local demo input used by `demo_process.py`.

**`skills/petty-cash-receipt-assistant/`: project skill packaging**
- `SKILL.md`: human-readable workflow and domain constraints for the assistant.

**`temp/`: runtime output and session artifacts**
- Session folders contain uploaded images, preprocessed images, annotated images, JSON results, CSV exports, charts, and dashboards.

## 4. Core Modules & Components

### `bot.py`
Telegram orchestration layer.

Responsibilities:
- Loads configuration and initializes `SessionStore`.
- Registers Telegram commands: `/start`, `/help`, `/summary`, `/dashboard`, `/export`, `/check`, `/claim`, `/reset`.
- Accepts photos and image documents.
- Downloads uploads into the current chat session image directory.
- Calls `process_receipt_image()` for each uploaded image.
- Formats the receipt summary as a compact verdict card.
- Sends annotated images, charts, CSVs, dashboard files, and pre-submission status messages.

Key behavior:
- Uses `ChatAction.UPLOAD_PHOTO` and `ChatAction.UPLOAD_DOCUMENT` while processing.
- Treats all output as review support only; it never approves claims.
- Supports both Telegram photo messages and image documents.
- Annotated image captions summarize OCR field confidence using `claim.field_confidence`.
- The verdict card uses `ReceiptClaim.readiness_score()` and `ReceiptClaim.readiness_label()` to show a 10-block readiness bar.

### `processor.py`
End-to-end receipt pipeline.

Responsibilities:
- Loads the original image.
- Resizes large images for processing and quality scoring.
- Runs quality checks.
- Builds the OCR-preprocessed image.
- Runs the selected OCR engine.
- Falls back to demo OCR text when provided.
- Applies rule-based extraction.
- Applies optional LLM refinement and guidance.
- Annotates OCR regions on the original image.
- Persists a JSON result artifact.

Output:
- Returns a `ProcessedReceipt` containing the claim, quality report, and optional image paths.

### `session_store.py`
Session lifecycle and filesystem layout.

Responsibilities:
- Tracks sessions in memory by Telegram chat ID.
- Creates session directories on demand.
- Stores receipt results in a per-chat list.
- Resets a session and optionally retains files.
- Computes batch insights for category counts, duplicate receipt dates, missing-field counts, and the most common category.

Session layout:
- `temp/sessions/<chat_id>/images/`
- `temp/sessions/<chat_id>/outputs/`

### `config.py`
Environment configuration loader.

Responsibilities:
- Calls `load_dotenv()`.
- Reads environment variables into a frozen `Settings` dataclass.
- Normalizes provider flags and booleans.

### `demo_process.py`
Local one-file demo.

Responsibilities:
- Accepts a path to a receipt image.
- Creates a synthetic sample receipt if `samples/sample_receipt.jpg` is missing.
- Processes the image through the same pipeline as Telegram.
- Exports CSV, chart, dashboard, and prints a console summary.

### `ocr/engine.py`
OCR backend abstraction.

Responsibilities:
- Defines the `OCREngine` interface.
- Implements `TesseractOCREngine` using `pytesseract.image_to_string()` and `image_to_data()`.
- Implements `EasyOCREngine` for optional future use.
- Auto-detects common Windows Tesseract install paths.

Output shape:
- `tuple[text, list[OCRBox], error_message]`

### `cv/preprocess.py`
Image preprocessing pipeline.

Responsibilities:
- Loads images with OpenCV.
- Resizes large inputs to a max side length of 1800 pixels.
- Converts to grayscale.
- Applies denoising, CLAHE contrast enhancement, and adaptive thresholding.
- Saves intermediate images to disk.

### `cv/quality.py`
Quality heuristics.

Responsibilities:
- Computes blur score from Laplacian variance.
- Measures brightness and contrast.
- Flags blurry, low-light, very bright, low-contrast, and low-resolution/cropped images.
- Produces a `QualityReport` with numeric scores and human-readable warnings.

### `cv/annotate.py`
Annotation renderer.

Responsibilities:
- Loads the original image.
- Draws orange rectangles around OCR boxes with confidence >= 30.
- Writes a fallback message if no OCR regions are detected.

### `extraction/schema.py`
Data contracts.

Responsibilities:
- Defines `OCRBox`, `QualityReport`, `ReceiptClaim`, `ProcessedReceipt`, and `DashboardInsights`.
- Provides helper methods for display and CSV row conversion.
- `ReceiptClaim` stores `field_confidence` plus readiness helpers for the Telegram verdict card.

### `extraction/rule_based.py`
Rule-based receipt extraction.

Responsibilities:
- Normalizes OCR text.
- Extracts dates from numeric and Malay month formats.
- Extracts receipt numbers from receipt/invoice/voucher labels.
- Extracts amounts from RM/MYR and decimal patterns.
- Detects tax/SST/service tax from keyword lines.
- Detects payment method from keyword groups.
- Chooses a merchant/payee candidate from the top lines.
- Builds a description from merchant and category.
- Computes missing-field checklist and confidence level.
- Populates `field_confidence` for date, amount, merchant, receipt number, payment method, and category.

Important heuristics:
- If a total keyword exists, the largest amount on that line is selected.
- If no total keyword exists, the largest visible amount is selected with a review note.
- Missing fields are expressed as `Needs review` or `None`.
- `field_confidence` is set to `missing`, `low`, or `high` based on missing fields and overall confidence.

### `extraction/categorizer.py`
Category classifier.

Responsibilities:
- Maps receipt text keywords to categories such as Stationery, Printing & Photocopy, Refreshment, Meals, Transport / Grab / Parking, Office Supplies, and Event Materials.
- Falls back to `Miscellaneous` with a review note when no keyword matches.

### `extraction/llm_client.py`
LLM abstraction and fallback logic.

Responsibilities:
- Returns a mock/rule-only client by default.
- Supports OpenAI-compatible chat completion APIs and an ILMU-compatible configuration.
- Refines claims after OCR text exists.
- Generates dashboard insights.
- Adds local guidance when the model is absent, unavailable, or fails.

Critical design constraint:
- LLM output is advisory only. It must not fabricate missing data, approve claims, or replace the local extraction path.

### `reports/export_csv.py`
Tabular export.

Responsibilities:
- Converts `ProcessedReceipt` or `ReceiptClaim` lists into a `pandas.DataFrame`.
- Writes CSV output with a fixed column order.

CSV columns:
- `date`
- `merchant`
- `receipt_no`
- `description`
- `category`
- `amount_myr`
- `tax_myr`
- `payment_method`
- `confidence`
- `missing_fields`
- `notes`
- `source_file`

### `reports/charts.py`
Spending visualizations.

Responsibilities:
- Aggregates category totals from receipts with detected amounts.
- Generates a bar chart PNG using Matplotlib.
- Returns `None` when no amounts are available.

### `reports/dashboard.py`
HTML dashboard generator.

Responsibilities:
- Builds a standalone HTML page with embedded CSS.
- Shows KPI tiles, category spending, review status, AI insights, missing-field checklist, per-receipt guidance cards, and a receipt table.
- Encodes warnings and confidence visually with colored pills and an attention meter.

## 5. Key Skills & Patterns

**Pipeline architecture:** A linear pipeline from image intake to preprocessing, OCR, extraction, refinement, and reporting.

**Separation of concerns:**
- Bot orchestration is isolated from OCR, extraction, and reporting.
- OCR engines are swappable behind a small interface.
- LLM behavior is isolated behind client classes.
- Reporting modules operate on typed receipt objects rather than raw OCR text.

**Graceful degradation:**
- If OCR fails, the app still returns a useful reviewable result.
- If the LLM is unavailable, rule-based guidance remains usable.
- If chart generation has no data, it returns `None` instead of raising.
- If dashboard AI generation fails, local dashboard insights are used.

**Human-review-first design:**
- Missing or uncertain fields are surfaced explicitly.
- Claims are prepared, not approved.
- Review checklists and risk flags are part of the normal output.

**Malaysia-specific heuristics:**
- RM/MYR currency assumptions.
- Malay date/month keywords.
- Local expense categories and receipt vocabulary.

**Deterministic defaults with optional AI enhancement:**
- Rule-based extraction is the baseline.
- LLMs can refine and explain but do not replace the baseline.

**Temporary session model:**
- Each Telegram chat gets its own folder under `temp/sessions/`.
- Runtime artifacts are treated as disposable unless `RETAIN_RECEIPTS=true`.

## 6. Use Cases

### Primary use case: receipt-to-claim preparation
A student photographs a receipt and receives a structured claim row.

Example:
- Merchant: `KEDAI ALAT TULIS MAJU`
- Date: `19/05/2026`
- Amount: `RM 35.48`
- Category: `Stationery`
- Missing fields: `receipt/voucher number`
- Output: CSV-ready row plus review notes

The Telegram receipt response now uses a compact verdict card with a header line, readiness bar, numbered fix list, and a single verified-fields line instead of the longer AI narrative block.

### Primary use case: petty cash voucher review
A user uploads voucher images and gets an extractable summary with quality warnings and human-review prompts.

### Secondary use case: batch session summaries
A user sends multiple receipts and then runs `/summary` to see:
- total amount claimed
- category breakdown
- missing-field checklist
- spending chart

### Secondary use case: pre-submission review and packet export
A user runs `/check` to see whether the current batch is ready to submit, and `/claim` to receive the CSV, chart, and dashboard in one packet.

### Secondary use case: visual reporting for review
A user runs `/dashboard` to receive an HTML dashboard with:
- category spending bar diagram
- review status donut
- receipt-by-receipt table
- AI-generated or local review guidance

### Secondary use case: export to spreadsheet workflow
A user runs `/export` to receive a CSV file that can be pasted into claim sheets or spreadsheet templates.

### Secondary use case: local demo and development
A developer runs `python -m demo_process samples/sample_receipt.jpg` to exercise the pipeline without Telegram.

## 7. API Endpoints / Interface

There are no HTTP API endpoints or web server routes in this project.

**Telegram command interface:**
- `/start`: introduction and workflow summary
- `/help`: same help text as `/start`
- `/summary`: session summary with totals, categories, missing fields, and chart image
- `/dashboard`: standalone HTML dashboard export
- `/export`: CSV export
- `/check`: pre-submission go/no-go decision with blocking and non-blocking items
- `/claim`: submission packet export containing CSV, chart, and dashboard
- `/reset`: clear current chat session

**Telegram media interface:**
- Photo upload: processed as a receipt image
- Image document upload: processed as a receipt image

**Telegram receipt card interface:**
- Header line: merchant, date, amount, and category
- Readiness bar: 10-block `█`/`░` indicator derived from `ReceiptClaim.readiness_score()`
- Fix list: numbered `⚠️ Fix before submitting` section for missing fields
- Verified line: `✓ Verified` summary of populated receipt fields

**CLI interface:**
- `python -m demo_process samples/sample_receipt.jpg`

**Output formats:**
- Telegram verdict card summary
- Telegram photo reply for annotated OCR image and chart
- CSV file
- HTML dashboard file
- JSON result artifact per processed receipt

## 8. Data Models

All major data contracts are defined in `extraction/schema.py`.

### `OCRBox`
Represents a detected OCR token/region.
- `text: str`
- `confidence: float`
- `left: int`
- `top: int`
- `width: int`
- `height: int`

### `QualityReport`
Represents heuristic image quality checks.
- `label: str`
- `blur_score: float`
- `brightness: float`
- `contrast: float`
- `warnings: list[str]`

### `ReceiptClaim`
Represents the extracted claim row.
- `merchant: str`
- `receipt_no: str`
- `date: str`
- `amount_myr: Optional[float]`
- `tax_myr: Optional[float]`
- `payment_method: str`
- `description: str`
- `category: str`
- `confidence: str`
- `field_confidence: dict[str, str]`
- `missing_fields: list[str]`
- `notes: list[str]`
- `ai_category_reason: str`
- `ai_review_checklist: list[str]`
- `ai_student_explanation: str`
- `ai_suggested_purpose: str`
- `ai_risk_flags: list[str]`
- `source_file: str`
- `ocr_text: str`

Helper methods:
- `readiness_score(quality_warnings)` returns a 0-100 readiness score for submission.
- `readiness_label(score)` returns `Ready to submit`, `Needs minor fixes`, or `Needs review`.
- `amount_display()` returns a formatted RM string or `Needs review`.
- `tax_display()` returns formatted tax or `Not visible`.
- `csv_row()` returns a flat export dictionary.

Field confidence values:
- `missing`: the field is absent from the claim review
- `low`: the overall claim confidence is low
- `high`: the field is present and not low-confidence

### `ProcessedReceipt`
Bundles the claim, quality report, and generated artifact paths.
- `claim: ReceiptClaim`
- `quality: QualityReport`
- `annotated_image_path: Optional[str]`
- `preprocessed_image_path: Optional[str]`
- `created_at: str`

### `DashboardInsights`
Represents batch-level narrative content.
- `batch_summary: str`
- `student_learning_note: str`
- `action_items: list[str]`
- `spending_observations: list[str]`
- `review_warnings: list[str]`
- `source: str`

### Session storage model
`session_store.py` keeps:
- `UserSession.chat_id`
- `UserSession.root_dir`
- `UserSession.receipts`
- `SessionStore.get_insights()` returns `category_counts`, `duplicate_dates`, `missing_field_count`, and `top_category`.

No database tables or relational entities exist in the current codebase.

## 9. Configuration

Configuration is loaded from environment variables through `config.py` and `.env`.

**Environment variables:**
- `TELEGRAM_BOT_TOKEN`: required for Telegram bot mode
- `OCR_ENGINE`: `tesseract` or `easyocr`; default `tesseract`
- `TESSERACT_CMD`: explicit path to `tesseract.exe` when auto-detection fails
- `LLM_PROVIDER`: `mock`, `ilmu`, or `openai_compatible`; default `mock`
- `ILMU_API_KEY`
- `ILMU_BASE_URL`
- `ILMU_CHAT_COMPLETIONS_URL`
- `ILMU_MODEL`
- `OPENAI_COMPATIBLE_API_KEY`
- `OPENAI_COMPATIBLE_BASE_URL`
- `OPENAI_COMPATIBLE_MODEL`
- `TEMP_DIR`: output root; default `temp`
- `RETAIN_RECEIPTS`: `true`, `yes`, or `1` to keep session files after `/reset`

**External runtime dependency:**
- Tesseract OCR desktop binary must be installed separately.

**Important defaults:**
- `OCR_ENGINE=tesseract`
- `LLM_PROVIDER=mock`
- `TEMP_DIR=temp`
- `RETAIN_RECEIPTS=false`

## 10. Common Workflows

### Run the Telegram bot
1. Create and activate a virtual environment.
2. Install `requirements.txt`.
3. Install Tesseract OCR.
4. Create `.env` with `TELEGRAM_BOT_TOKEN` and optional OCR/LLM settings.
5. Run `python bot.py`.

### Process a receipt image locally
1. Place an image in `samples/` or point to any local image file.
2. Run `python -m demo_process <image_path>`.
3. Review the terminal summary and generated files under `temp/demo/`.

### Add or adjust extraction logic
1. Inspect `extraction/rule_based.py` for regex and keyword heuristics.
2. Update category mappings in `extraction/categorizer.py` if needed.
3. Keep `ReceiptClaim` fields consistent with CSV, verdict-card, and dashboard expectations.
4. Validate that missing-field logic, readiness scoring, and confidence labels still make sense.

### Add a new report or export
1. Extend the Pydantic models if the new output needs extra fields.
2. Add a helper in `reports/`.
3. Wire the new command or export into `bot.py` and/or `demo_process.py`.
4. Keep outputs deterministic and review-friendly.

### Change OCR behavior
1. Update `ocr/engine.py` or add a new engine class.
2. Preserve the `(text, boxes, error)` contract.
3. Keep `processor.py` tolerant of OCR failure.

### Reset a session safely
1. Call `/reset` in Telegram.
2. Files are deleted unless `RETAIN_RECEIPTS=true`.
3. In-memory receipts are cleared or preserved according to the retention flag.

## 11. Dependencies

**Python packages from `requirements.txt`:**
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

**External services:**
- Telegram Bot API
- Optional ILMU or other OpenAI-compatible chat completion endpoints

**External system dependency:**
- Tesseract executable installed on the host machine

**Not currently used:**
- Database server
- Queue system
- Docker image
- CI/CD workflow files
- Test framework files

## 12. Error Handling

**OCR-related failures:**
- Missing `pytesseract` produces a clear engine-level error string.
- Tesseract runtime failures are captured and stored as notes.
- If OCR returns no text, the pipeline keeps running and marks fields for review.

**Image-related failures:**
- `cv2.imread()` failure raises a `ValueError`.
- Telegram non-image uploads return a friendly prompt.
- Annotation generation returns `None` if the original image cannot be loaded.

**LLM-related failures:**
- Missing API keys or URLs fall back to rule-based extraction.
- HTTP errors, invalid JSON, or timeout failures are caught and converted into notes or fallback insights.
- The pipeline never depends on successful LLM calls to produce a usable result.

**Data-quality failures:**
- Missing date, merchant, receipt number, payment method, or total amount are surfaced in `missing_fields`.
- Low-confidence or ambiguous categories fall back to `Miscellaneous`.
- Quality warnings are shown alongside the result.

**Operational edge cases:**
- Empty sessions are handled gracefully in `/summary`, `/export`, `/check`, `/claim`, and `/dashboard`.
- Chart generation returns `None` when no amounts were detected.
- Dashboard generation still works with local insights when AI generation is unavailable.

## 13. Testing Strategy

There is no dedicated test suite in the repository right now.

Observed state:
- No `tests/` directory
- No `pytest` configuration
- No CI workflow files
- No linting config files

Practical validation strategy for this repo:
- Run `python bot.py` with a real Telegram token for integration testing.
- Run `python -m demo_process samples/sample_receipt.jpg` for an offline end-to-end smoke test.
- Inspect generated CSV, HTML, PNG, and JSON artifacts under `temp/`.
- Verify receipt extraction against synthetic or real sample images.

If you add tests later, the most valuable targets are:
- rule-based extraction functions
- category mapping
- session reset and insight behavior
- CSV export schema
- dashboard HTML generation
- OCR fallback handling

## 14. Build & Deployment

**Build status:** No formal build system is defined.

**Deployment status:** No CI/CD pipeline, Dockerfile, or cloud deployment configuration is present in the repo.

**Current run modes:**
- Local Telegram bot process via `python bot.py`
- Local demo via `python -m demo_process ...`

**Artifacts written during runtime:**
- `temp/sessions/<chat_id>/images/`
- `temp/sessions/<chat_id>/outputs/`
- `temp/demo/`

**Likely deployment model:**
- Run as a long-lived Python process on a machine that has Telegram access and Tesseract installed.

**No current automation found for:**
- container builds
- server deployment
- scheduled jobs
- release packaging

## 15. Contribution Guidelines

No formal `CONTRIBUTING.md` exists, so use the repository’s current style and architecture as the guide.

Recommended conventions:
- Keep changes small and focused.
- Preserve the human-review boundary.
- Prefer deterministic rule-based behavior as the baseline.
- Add optional AI features without making them mandatory.
- Keep file paths, CSV headers, verdict-card wording, and model fields stable unless you are intentionally changing the data contract.
- Avoid overcomplicating the dashboard or Telegram responses.

Code style observed in the repo:
- Type hints throughout
- Pydantic models for structured data
- Frozen settings dataclass
- Small helper functions with clear names
- Minimal class hierarchy and straightforward procedural orchestration
- English user-facing text, with Malaysian receipt vocabulary where appropriate

Commit / PR process:
- Not defined in-repo.
- If you create a PR, summarize behavioral changes, sample outputs, and any new environment variables.

## 16. Known Limitations

- OCR quality depends heavily on image clarity and the installed Tesseract binary.
- Handwritten, skewed, crumpled, cropped, low-light, or glare-heavy receipts may still need manual correction.
- Merchant extraction is heuristic and can pick up noisy leading text.
- Amount extraction is intentionally simple and may select the wrong figure on complex receipts.
- Category classification is keyword-based and will fall back to `Miscellaneous` when the text is ambiguous.
- The optional LLM layer is advisory only and may be unavailable, misconfigured, or rate-limited.
- There is no persistent database; session data lives in memory and temp folders only.
- There is no built-in user authentication or permission system.
- The project does not currently include automated tests, CI, or deployment manifests.
- The Telegram verdict card is intentionally compact and skips the richer AI explanation block shown in dashboards.
- The dashboard styling is intentionally self-contained rather than using a front-end framework.

## 17. Glossary

- **Petty cash:** Small cash expenses paid locally and later claimed back through accounting.
- **Claim row:** A single spreadsheet or CSV record representing one expense receipt.
- **Receipt/voucher number:** The document identifier printed on the receipt or voucher.
- **OCR:** Optical character recognition; converting image text into machine-readable text.
- **CLAHE:** Contrast Limited Adaptive Histogram Equalization; used here to improve image contrast before OCR.
- **LLM:** Large language model; used here only as an optional cleanup/explanation layer.
- **RM / MYR:** Malaysian Ringgit, the currency used by the project.
- **Human review:** Manual checking by a person before submission or approval.
- **Needs review:** The sentinel value used when the system is not confident.
- **Miscellaneous:** The fallback expense category when no keyword match is found.
- **Session:** A per-chat temporary working set containing uploaded images and outputs.
- **Annotated image:** Original image with OCR regions drawn on top for debugging and review.
- **Dashboard:** A standalone HTML report summarizing batch receipts, categories, and review status.
- **Verdict card:** The compact Telegram summary showing readiness, fixes, and verified fields.

## Repository Notes for LLMs

- Treat this repository as a prototype, not a production accounting system.
- Do not invent database tables, REST endpoints, or CI workflows that are not present.
- When adding features, preserve the claim-preparation-only boundary.
- The most important files for behavioral changes are `processor.py`, `extraction/rule_based.py`, `extraction/llm_client.py`, `reports/dashboard.py`, `session_store.py`, and `bot.py`.
- The most important data contract is `ReceiptClaim` in `extraction/schema.py`.

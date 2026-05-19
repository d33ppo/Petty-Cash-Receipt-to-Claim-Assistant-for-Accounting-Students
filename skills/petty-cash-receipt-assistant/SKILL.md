# Petty Cash Receipt-to-Claim Assistant

## Skill name

Petty Cash Receipt-to-Claim Assistant

## Target user

Accounting students, petty cash custodians, student society treasurers, and junior admin staff in Malaysia.

## Real-world problem

Users manually transfer receipt and petty cash voucher details into claim sheets. This is slow and error-prone, especially when receipts are blurry, cropped, low-light, or inconsistent in format.

This skill helps users prepare structured petty cash claim rows from receipt images through Telegram. It does not approve claims.

## Input format

- Telegram photo upload
- Telegram image document upload
- Local image path for CLI demo
- Supported practical formats depend on OpenCV: JPG, JPEG, PNG, and similar common image files

## CV/image-processing methods

1. Resize large images to a manageable maximum side length.
2. Convert image to grayscale.
3. Apply denoising with OpenCV fast non-local means.
4. Enhance contrast with CLAHE.
5. Apply adaptive thresholding for OCR readability.
6. Detect blur using variance of Laplacian.
7. Check brightness using grayscale mean.
8. Check contrast using grayscale standard deviation.
9. Warn when images appear blurry, low-light, very bright, low-contrast, low-resolution, or possibly cropped.
10. Generate an annotated image with OCR/text bounding boxes when available.

## Step-by-step workflow

1. User sends `/start`.
2. Assistant explains its purpose, commands, and human-review boundary.
3. User uploads one or more receipt or voucher images.
4. System temporarily saves uploaded images under a session folder.
5. System preprocesses each image with OpenCV.
6. System performs quality checks.
7. System runs OCR through a modular OCR engine.
8. System applies rule-based regex extraction for date, receipt number, amount, tax, and payment method.
9. System applies keyword-based category classification.
10. If configured, an LLM provider can refine cleanup/classification after OCR text exists.
11. The LLM can add a category reason, suggested purpose, student explanation, and review checklist.
12. If no LLM is configured or the call fails, the rule-based fallback remains usable.
13. Assistant returns a Telegram summary, missing-field checklist, AI review guidance, suggested claim row, and annotated image.
14. User sends `/summary` to summarize session receipts.
15. User sends `/dashboard` to receive a visual HTML dashboard with diagrams and plain-language insights.
16. User sends `/export` to receive a CSV claim table.
17. User sends `/reset` to clear the current session.

## Output format

Telegram result after each receipt:

```text
Receipt processed ✅

Merchant/Payee: <value or Needs review>
Date: <value or Needs review>
Total: RM <value or Needs review>
Tax/SST: RM <value or Not visible>
Category: <category>
Quality: <Good / Blurry / Low light / Needs review>
Confidence: <High / Medium / Low>

Missing or uncertain fields:
- <list>

Suggested claim row:
Date | Merchant/Payee | Description | Category | Amount (RM) | Tax/SST | Notes
```

CSV export columns:

```text
date, merchant, receipt_no, description, category, amount_myr, tax_myr, payment_method, confidence, missing_fields, notes, source_file
```

JSON result files are saved in the temporary output folder for demo/debugging.

HTML dashboard output:

- key totals for receipts, claim amount, average receipt, top category, and review count
- category spending bar diagram
- review-status donut diagram
- plain-language insights for non-technical users
- AI batch summary and student learning note when an LLM provider is configured
- AI recommended next steps and review warnings
- missing-field checklist
- receipt-by-receipt review table
- reminder that original receipts must still be checked by a human

## Limitation handling

- If OCR returns no text, mark fields as `Needs review`.
- If total amount is not near a total-related keyword, choose the largest visible RM-like amount only with a review note.
- If date, merchant, receipt number, or payment method is missing, include it in the missing-field checklist.
- If the receipt image is blurry, low-light, low-contrast, too bright, low-resolution, or possibly cropped, show a warning.
- If LLM provider details are missing, use the rule-based fallback.
- If the LLM call fails, continue with rule-based extraction and add a note.
- If AI insight generation fails, continue with local dashboard insights.

## Ethical/accounting boundary

- The assistant must not fabricate receipt fields.
- If OCR is uncertain, mark the field as `Needs review`.
- The assistant must not approve or reject claims automatically.
- The assistant only prepares structured claim data for human review.
- Warn about blurry, cropped, low-light, or incomplete receipts.
- Do not store receipts permanently unless explicitly configured.
- Mask or avoid exposing sensitive personal information where possible.
- Users remain responsible for checking original receipts against the claim row.

## Telegram commands

- `/start`: introduce the assistant and workflow
- `/help`: show available commands
- `/summary`: summarize current session receipts, total amount, category breakdown, missing fields, and chart
- `/dashboard`: send a standalone HTML dashboard with diagrams, receipt table, and plain-language review insights
- `/export`: send CSV claim table
- `/reset`: clear the current session

## Examples

Example input:

```text
User uploads a receipt image from Kedai Alat Tulis Maju.
```

Example output:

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

Example uncertain output:

```text
Receipt processed ✅

Merchant/Payee: Needs review
Date: Needs review
Total: RM 12.50
Tax/SST: Not visible
Category: Miscellaneous
Quality: Blurry
Confidence: Low

Missing or uncertain fields:
- merchant/payee
- date
- receipt/voucher number
- payment method
```

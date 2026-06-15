"""
pettycash_gateway.py
Telegram bot — PettyCash Check CV Skill
Full workflow: voucher + receipt pair checking with session management.
WID3013 Practical CV Skill Assignment
"""
import json
import os
import subprocess
import csv
import io
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from telegram import Update, InputFile
from telegram.ext import Application, MessageHandler, CommandHandler, filters, ContextTypes

load_dotenv()

# ── Config ────────────────────────────────────────────────────────────────────
BOT_TOKEN      = os.getenv("GATEWAY_BOT_TOKEN", "")
OPENROUTER_KEY = os.getenv("GATEWAY_OPENROUTER_KEY", "")
ALLOWED        = set(int(x) for x in os.getenv("GATEWAY_ALLOWED_USERS", "").split(",") if x)
PROJECT_DIR    = Path(r"D:\um\pettycash\Petty-Cash-Receipt-to-Claim-Assistant-for-Accounting-Students")
PYTHON         = PROJECT_DIR / ".venv/Scripts/python.exe"
BRIDGE         = PROJECT_DIR / "hermes_bridge.py"
# ─────────────────────────────────────────────────────────────────────────────

# Session state keys
STATE_IDLE      = "idle"
STATE_VOUCHER   = "waiting_receipt"   # voucher received, waiting for receipt
STATE_COMPLETE  = "complete"          # pair complete


def run_cv_pipeline(image_path: str) -> dict:
    """Run the real OpenCV + Tesseract pipeline via hermes_bridge.py"""
    result = subprocess.run(
        [str(PYTHON), str(BRIDGE), image_path],
        capture_output=True, text=True, timeout=60
    )
    if result.returncode != 0:
        return {"error": result.stderr}
    return json.loads(result.stdout)


def format_cv_report(data: dict, doc_type: str = "document") -> str:
    """Format CV processing report"""
    cv         = data.get("cv_processing", {})
    fields     = data.get("extracted_fields", {})
    missing    = data.get("missing_fields", [])
    status     = data.get("status", "Needs Review")
    score      = data.get("readiness_score", 0)
    checklist  = data.get("ai_checklist", [])
    risk_flags = data.get("ai_risk_flags", [])
    conf       = data.get("field_confidence", {})

    blur         = cv.get("blur_score", 0)
    blur_label   = "Sharp" if blur > 100 else "Blurry"
    brightness   = cv.get("brightness", 0)
    bright_label = "Good" if 50 < brightness < 220 else ("Too bright" if brightness >= 220 else "Too dark")
    steps        = cv.get("preprocessing", [])
    steps_text   = "\n".join(f"   {i+1}. {s}" for i, s in enumerate(steps))
    warnings     = ", ".join(cv.get("quality_warnings", [])) or "None"
    status_label = "READY TO SUBMIT" if status == "Ready to Submit" else "NEEDS REVIEW"

    report = (
        f"CV PIPELINE REPORT — {doc_type.upper()}\n"
        "==========================\n\n"
        "A. Image Preprocessing (OpenCV)\n"
        f"{steps_text}\n\n"
        "B. Image Quality Assessment\n"
        f"   Blur score  : {blur:.1f} - {blur_label}\n"
        f"   Brightness  : {brightness:.1f} - {bright_label}\n"
        f"   OCR engine  : {cv.get('ocr_engine', 'tesseract').upper()}\n"
        f"   Quality     : {cv.get('quality_label', 'Unknown')}\n"
        f"   Warnings    : {warnings}\n\n"
        "C. OCR Text Extraction (Tesseract)\n"
        f"   Merchant    : {fields.get('merchant', 'Not found')} [{conf.get('merchant', '?')}]\n"
        f"   Date        : {fields.get('date', 'Not found')} [{conf.get('date', '?')}]\n"
        f"   Amount      : {fields.get('amount_display', 'Not found')} [{conf.get('amount_myr', '?')}]\n"
        f"   Tax/SST     : {fields.get('tax_display', 'N/A')}\n"
        f"   Payment     : {fields.get('payment_method', 'Not found')} [{conf.get('payment_method', '?')}]\n"
        f"   Receipt No  : {fields.get('receipt_no', 'Not found')}\n"
        f"   Category    : {fields.get('category', 'Not found')}\n\n"
        "D. Field Completeness Check\n"
        f"   Missing fields : {', '.join(missing) if missing else 'None'}\n"
        f"   Confidence     : {fields.get('confidence', 'Unknown')}\n"
        f"   Readiness      : {score}%\n\n"
        "==========================\n"
        f"STATUS: {status_label}\n"
        "==========================\n"
    )

    if checklist:
        report += "\nREVIEW CHECKLIST:\n"
        for item in checklist:
            report += f"   - {item}\n"

    if risk_flags:
        report += "\nRISK FLAGS:\n"
        for flag in risk_flags:
            report += f"   - {flag}\n"

    return report.strip()


def format_pair_check(voucher_data: dict, receipt_data: dict) -> str:
    """Format combined voucher + receipt pair check — the core accounting control"""
    v_fields = voucher_data.get("extracted_fields", {})
    r_fields = receipt_data.get("extracted_fields", {})
    v_missing = voucher_data.get("missing_fields", [])
    r_missing = receipt_data.get("extracted_fields", {})

    v_amount = voucher_data.get("extracted_fields", {}).get("amount_myr", 0) or 0
    r_amount = receipt_data.get("extracted_fields", {}).get("amount_myr", 0) or 0

    # Amount match check
    if v_amount and r_amount:
        diff = abs(v_amount - r_amount)
        if diff < 0.01:
            match_result = "MATCH"
            match_icon   = "PASS"
        else:
            match_result = f"MISMATCH — difference: RM {diff:.2f}"
            match_icon   = "FAIL"
    else:
        match_result = "Cannot compare — amount not found in one or both documents"
        match_icon   = "UNKNOWN"

    # Signature check
    v_sig = "Found" if "signature" not in str(v_missing).lower() else "Not found"

    # All missing fields combined
    all_missing = []
    if v_missing:
        all_missing += [f"Voucher: {f}" for f in v_missing]
    r_missing_list = receipt_data.get("missing_fields", [])
    if r_missing_list:
        all_missing += [f"Receipt: {f}" for f in r_missing_list]

    # Determine final status
    blocking = []
    if match_icon == "FAIL":
        blocking.append("Amount mismatch between voucher and receipt")
    if v_sig == "Not found":
        blocking.append("Voucher signature missing")
    if all_missing:
        blocking.append(f"Missing fields: {', '.join(all_missing)}")
    v_quality = voucher_data.get("cv_processing", {}).get("quality_label", "")
    r_quality = receipt_data.get("cv_processing", {}).get("quality_label", "")
    if "blur" in v_quality.lower() or "poor" in v_quality.lower():
        blocking.append("Voucher image quality poor — retake photo")
    if "blur" in r_quality.lower() or "poor" in r_quality.lower():
        blocking.append("Receipt image quality poor — retake photo")

    final_status = "READY TO SUBMIT" if not blocking else "NEEDS REVIEW"

    report = (
        "PETTY CASH CLAIM CHECK REPORT\n"
        "==============================\n\n"
        "VOUCHER\n"
        f"   Date         : {v_fields.get('date', 'Not found')}\n"
        f"   Claimed Amt  : {v_fields.get('amount_display', 'Not found')}\n"
        f"   Purpose      : {v_fields.get('description', v_fields.get('category', 'Not found'))}\n"
        f"   Signature    : {v_sig}\n"
        f"   Image Quality: {v_quality or 'Unknown'}\n\n"
        "RECEIPT\n"
        f"   Merchant     : {r_fields.get('merchant', 'Not found')}\n"
        f"   Date         : {r_fields.get('date', 'Not found')}\n"
        f"   Receipt Amt  : {r_fields.get('amount_display', 'Not found')}\n"
        f"   Tax/SST      : {r_fields.get('tax_display', 'N/A')}\n"
        f"   Payment      : {r_fields.get('payment_method', 'Not found')}\n"
        f"   Image Quality: {r_quality or 'Unknown'}\n\n"
        "AMOUNT MATCH\n"
        f"   Voucher amount : RM {v_amount:.2f}\n"
        f"   Receipt amount : RM {r_amount:.2f}\n"
        f"   Result         : {match_icon} — {match_result}\n\n"
        f"MISSING FIELDS : {', '.join(all_missing) if all_missing else 'None'}\n\n"
        "==============================\n"
        f"FINAL STATUS: {final_status}\n"
        "==============================\n"
    )

    if blocking:
        report += "\nISSUES TO FIX BEFORE SUBMITTING:\n"
        for i, issue in enumerate(blocking, 1):
            report += f"{i}. {issue}\n"
    else:
        report += (
            "\nWHAT TO DO NEXT\n"
            "Your claim pair looks complete. You may proceed to:\n"
            "1. Print or attach both documents together\n"
            "2. Submit to your treasurer or admin for final approval\n"
            "3. Use /claim to see your full claim summary\n"
            "4. Use /export to download a CSV record\n"
        )

    report += "\nWarning: For human review only. This assistant does not approve claims."
    return report.strip()


async def ask_hermes(cv_json: dict, context_note: str = "") -> str:
    """Send CV result to Hermes/OpenRouter for natural language recommendation"""
    import httpx
    prompt = (
        "You are a petty cash document checker using the PettyCash Check skill.\n"
        f"{context_note}\n"
        "The computer vision pipeline already ran and produced this result:\n\n"
        f"{json.dumps(cv_json, indent=2)}\n\n"
        "Give a clear 3-5 sentence practical recommendation:\n"
        "1. State the final status (Ready to Submit or Needs Review)\n"
        "2. Explain what the CV pipeline found\n"
        "3. Tell the user exactly what to do next\n"
        "Keep it simple for a non-technical accounting student."
    )
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": "google/gemma-3-27b-it:free",
                "messages": [{"role": "user", "content": prompt}]
            },
            timeout=30
        )
        result = response.json()
        return result["choices"][0]["message"]["content"]


async def process_image(update: Update, context: ContextTypes.DEFAULT_TYPE, doc_type: str) -> dict:
    """Download image and run CV pipeline. Returns data dict."""
    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    temp_dir = PROJECT_DIR / "temp" / "telegram_input"
    temp_dir.mkdir(parents=True, exist_ok=True)
    image_path = temp_dir / f"img_{photo.file_unique_id}.jpg"
    await file.download_to_drive(str(image_path))

    await update.message.reply_text(
        f"Running CV pipeline on {doc_type}:\n"
        "1. OpenCV preprocessing (grayscale, CLAHE, threshold, denoise)\n"
        "2. Blur and brightness detection\n"
        "3. Tesseract OCR text extraction\n"
        "4. Field completeness check\n"
        "5. Generating annotated image..."
    )

    data = run_cv_pipeline(str(image_path))
    return data


async def send_annotated(update: Update, data: dict, label: str):
    """Send annotated image to Telegram if available"""
    annotated = data.get("annotated_image")
    if annotated and Path(annotated).exists():
        with open(annotated, "rb") as f:
            await update.message.reply_photo(
                photo=InputFile(f),
                caption=f"Annotated image — {label}\nGreen: high confidence | Amber: medium | Red: low"
            )


async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if ALLOWED and user_id not in ALLOWED:
        await update.message.reply_text("Access denied.")
        return

    state = context.user_data.get("state", STATE_IDLE)

    # ── STATE: waiting for receipt after voucher ──────────────────────────────
    if state == STATE_VOUCHER:
        await update.message.reply_text(
            "Receipt received. Running CV pipeline and comparing with your voucher..."
        )
        data = await process_image(update, context, "receipt")
        if "error" in data:
            await update.message.reply_text(f"CV pipeline error:\n{data['error']}")
            return

        # Send receipt CV report
        report = format_cv_report(data, "receipt")
        await update.message.reply_text(report)
        await send_annotated(update, data, "Receipt")

        # Store receipt data
        context.user_data["current_receipt"] = data
        context.user_data["state"] = STATE_COMPLETE

        # Run pair check automatically
        voucher_data = context.user_data.get("current_voucher", {})
        pair_report = format_pair_check(voucher_data, data)
        await update.message.reply_text(pair_report)

        # Save to session claims list
        claims = context.user_data.get("claims", [])
        claims.append({
            "voucher": voucher_data,
            "receipt": data,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "merchant": data.get("extracted_fields", {}).get("merchant", "Unknown"),
            "amount": data.get("extracted_fields", {}).get("amount_myr", 0),
            "amount_display": data.get("extracted_fields", {}).get("amount_display", "RM ?"),
            "status": data.get("status", "Needs Review"),
        })
        context.user_data["claims"] = claims

        # Hermes recommendation
        try:
            hermes_reply = await ask_hermes(
                {"voucher": voucher_data, "receipt": data},
                "A user submitted a voucher and receipt pair for petty cash claim checking."
            )
            await update.message.reply_text(f"Hermes Recommendation:\n\n{hermes_reply}")
        except Exception:
            pass

        await update.message.reply_text(
            "Pair check complete.\n"
            "Use /check to see go/no-go verdict\n"
            "Use /claim to see full claim summary\n"
            "Use /summary to see all claims this session\n"
            "Send another voucher image to start a new claim"
        )
        context.user_data["state"] = STATE_IDLE
        return

    # ── STATE: idle — treat image as voucher ─────────────────────────────────
    await update.message.reply_text(
        "Voucher received. Running CV pipeline..."
    )
    data = await process_image(update, context, "voucher")
    if "error" in data:
        await update.message.reply_text(f"CV pipeline error:\n{data['error']}")
        return

    # Send voucher CV report
    report = format_cv_report(data, "voucher")
    await update.message.reply_text(report)
    await send_annotated(update, data, "Voucher")

    # Store voucher and update state
    context.user_data["current_voucher"] = data
    context.user_data["state"] = STATE_VOUCHER

    # Hermes recommendation on voucher alone
    try:
        hermes_reply = await ask_hermes(
            data,
            "A user submitted a petty cash voucher image for checking."
        )
        await update.message.reply_text(f"Hermes:\n\n{hermes_reply}")
    except Exception:
        pass

    await update.message.reply_text(
        "Voucher processed. Now send the supporting RECEIPT image to complete the pair check."
    )


async def handle_check(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/check — go/no-go verdict on the current pair"""
    voucher = context.user_data.get("current_voucher")
    receipt = context.user_data.get("current_receipt")

    if not voucher and not receipt:
        await update.message.reply_text(
            "No documents processed yet.\n"
            "Send a voucher image first, then a receipt image."
        )
        return

    if voucher and not receipt:
        await update.message.reply_text(
            "Voucher received but receipt is missing.\n"
            "Send the supporting receipt image to complete the check."
        )
        return

    pair_report = format_pair_check(voucher, receipt)
    await update.message.reply_text(f"GO/NO-GO VERDICT\n\n{pair_report}")


async def handle_claim(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/claim — show full claim summary for current pair"""
    voucher = context.user_data.get("current_voucher")
    receipt = context.user_data.get("current_receipt")

    if not voucher or not receipt:
        await update.message.reply_text(
            "No complete claim pair found.\n"
            "Send a voucher image then a receipt image to start."
        )
        return

    v = voucher.get("extracted_fields", {})
    r = receipt.get("extracted_fields", {})
    v_amount = v.get("amount_myr", 0) or 0
    r_amount = r.get("amount_myr", 0) or 0
    match = "MATCH" if abs(v_amount - r_amount) < 0.01 else "MISMATCH"

    summary = (
        "CLAIM SUMMARY\n"
        "==============================\n"
        f"Date checked  : {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
        "VOUCHER DETAILS\n"
        f"   Date        : {v.get('date', 'Not found')}\n"
        f"   Amount      : {v.get('amount_display', 'Not found')}\n"
        f"   Purpose     : {v.get('description', v.get('category', 'Not found'))}\n"
        f"   Signature   : {'Present' if 'signature' not in str(voucher.get('missing_fields', [])).lower() else 'Missing'}\n\n"
        "RECEIPT DETAILS\n"
        f"   Merchant    : {r.get('merchant', 'Not found')}\n"
        f"   Date        : {r.get('date', 'Not found')}\n"
        f"   Amount      : {r.get('amount_display', 'Not found')}\n"
        f"   Tax/SST     : {r.get('tax_display', 'N/A')}\n"
        f"   Payment     : {r.get('payment_method', 'Not found')}\n"
        f"   Category    : {r.get('category', 'Not found')}\n\n"
        f"AMOUNT MATCH  : {match}\n"
        f"   Voucher     : RM {v_amount:.2f}\n"
        f"   Receipt     : RM {r_amount:.2f}\n\n"
        f"FINAL STATUS  : {receipt.get('status', 'Needs Review').upper()}\n"
        "==============================\n"
        "Warning: For human review only. Submit to authorized personnel."
    )
    await update.message.reply_text(summary)


async def handle_summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/summary — all claims this session"""
    claims = context.user_data.get("claims", [])
    if not claims:
        await update.message.reply_text(
            "No claims processed this session.\n"
            "Send a voucher image to start."
        )
        return

    float_amount = context.user_data.get("float", 0)
    total = sum(c.get("amount", 0) for c in claims)
    remaining = float_amount - total if float_amount else None

    lines = ["SESSION SUMMARY\n" + "="*30]
    for i, c in enumerate(claims, 1):
        icon = "OK" if c.get("status") == "Ready to Submit" else "!!"
        lines.append(
            f"{i}. [{icon}] {c.get('merchant', 'Unknown')}\n"
            f"   {c.get('amount_display', 'RM ?')} — {c.get('timestamp', '')}"
        )

    lines.append(f"\n{'='*30}")
    lines.append(f"Total claimed : RM {total:.2f}")
    if float_amount:
        lines.append(f"Float amount  : RM {float_amount:.2f}")
        lines.append(f"Remaining     : RM {remaining:.2f}")
    lines.append("\nUse /export to download CSV")

    await update.message.reply_text("\n".join(lines))


async def handle_export(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/export — export claims as CSV"""
    claims = context.user_data.get("claims", [])
    if not claims:
        await update.message.reply_text("No claims to export. Process some receipts first.")
        return

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "No", "Timestamp", "Merchant", "Date", "Amount (RM)",
        "Tax/SST", "Payment", "Category", "Status", "Missing Fields"
    ])

    for i, c in enumerate(claims, 1):
        r = c.get("receipt", {}).get("extracted_fields", {})
        missing = c.get("receipt", {}).get("missing_fields", [])
        writer.writerow([
            i,
            c.get("timestamp", ""),
            r.get("merchant", ""),
            r.get("date", ""),
            r.get("amount_myr", ""),
            r.get("tax_myr", ""),
            r.get("payment_method", ""),
            r.get("category", ""),
            c.get("status", ""),
            "; ".join(missing) if missing else ""
        ])

    output.seek(0)
    filename = f"petty_cash_claims_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    await update.message.reply_document(
        document=InputFile(io.BytesIO(output.getvalue().encode("utf-8")), filename=filename),
        caption="Petty cash claims export. For human review and record-keeping only."
    )


async def handle_float(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/float <amount> — set starting petty cash float"""
    args = context.args
    if not args:
        current = context.user_data.get("float", 0)
        await update.message.reply_text(
            f"Current float: RM {current:.2f}\n"
            "Usage: /float <amount>\nExample: /float 200"
        )
        return
    try:
        amount = float(args[0])
        context.user_data["float"] = amount
        await update.message.reply_text(f"Petty cash float set to RM {amount:.2f}")
    except ValueError:
        await update.message.reply_text("Invalid amount. Example: /float 200")


async def handle_reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/reset — clear session"""
    context.user_data.clear()
    await update.message.reply_text(
        "Session cleared. All claims and state reset.\n"
        "Send a voucher image to start a new session."
    )


async def handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "PettyCash Check — CV Skill\n"
        "================================\n"
        "I help accounting students check petty cash vouchers\n"
        "and receipts before submission.\n\n"
        "HOW TO USE\n"
        "1. Send your VOUCHER image\n"
        "2. Send your RECEIPT image\n"
        "3. I run the full CV pipeline:\n"
        "   - OpenCV preprocessing\n"
        "   - Tesseract OCR\n"
        "   - Field completeness check\n"
        "   - Amount matching\n"
        "   - Annotated image output\n"
        "4. Get a Ready/Needs Review verdict\n\n"
        "COMMANDS\n"
        "/check  — Go/no-go verdict on current pair\n"
        "/claim  — Full claim summary\n"
        "/summary — All claims this session\n"
        "/export — Download CSV record\n"
        "/float <amount> — Set petty cash float\n"
        "/reset  — Clear session\n\n"
        "Warning: For human review only.\n"
        "This assistant never approves or rejects claims."
    )


def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start",   handle_start))
    app.add_handler(CommandHandler("check",   handle_check))
    app.add_handler(CommandHandler("claim",   handle_claim))
    app.add_handler(CommandHandler("summary", handle_summary))
    app.add_handler(CommandHandler("export",  handle_export))
    app.add_handler(CommandHandler("float",   handle_float))
    app.add_handler(CommandHandler("reset",   handle_reset))
    app.add_handler(MessageHandler(filters.PHOTO, handle_image))
    print("PettyCash bot running...")
    app.run_polling()


if __name__ == "__main__":
    main()
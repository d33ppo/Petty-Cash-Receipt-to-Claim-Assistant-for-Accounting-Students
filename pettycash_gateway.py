"""
pettycash_gateway.py
Telegram bot — PettyCash Check CV Skill
Features:
- Single image flow (voucher then receipt separately)
- Album flow (send both images at once)
- PNG report card visual output
- Hermes AI recommendation
- Session management with CSV export
WID3013 Practical CV Skill Assignment
"""
import io
import json
import os
import subprocess
import csv
import sys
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
sys.path.insert(0, str(PROJECT_DIR))
# ─────────────────────────────────────────────────────────────────────────────

STATE_IDLE    = "idle"
STATE_VOUCHER = "waiting_receipt"


def run_cv_pipeline(image_path: str) -> dict:
    result = subprocess.run(
        [str(PYTHON), str(BRIDGE), image_path],
        capture_output=True, text=True, timeout=60
    )
    if result.returncode != 0:
        return {"error": result.stderr}
    return json.loads(result.stdout)




def classify_document(data: dict) -> str:
    """Classify CV output as voucher or receipt using field signals."""
    fields = data.get("extracted_fields", {})
    text   = json.dumps(data).lower()

    receipt_score = 0
    if fields.get("merchant"):       receipt_score += 3
    if fields.get("receipt_no"):     receipt_score += 2
    if fields.get("tax_myr"):        receipt_score += 2
    if fields.get("payment_method"): receipt_score += 2
    if any(k in text for k in ["receipt","resit","inv-","rc-"]):
        receipt_score += 2

    voucher_score = 0
    if any(k in text for k in ["voucher","baucar","approved by","petty cash","baucar tunai kecil"]):
        voucher_score += 3
    if any(k in text for k in ["purpose","tujuan","description","penerangan"]):
        voucher_score += 2
    if any(k in text for k in ["requested by","diminta","authorized","diluluskan"]):
        voucher_score += 2
    if fields.get("description"): voucher_score += 1

    if receipt_score > voucher_score:
        return "receipt"
    elif voucher_score > receipt_score:
        return "voucher"
    return "receipt" if fields.get("merchant") else "voucher"

def get_blocking_issues(voucher_data: dict, receipt_data: dict) -> list:
    v_fields  = voucher_data.get("extracted_fields", {})
    r_fields  = receipt_data.get("extracted_fields", {})
    v_missing = voucher_data.get("missing_fields", [])
    r_missing = receipt_data.get("missing_fields", [])
    v_amount  = v_fields.get("amount_myr", 0) or 0
    r_amount  = r_fields.get("amount_myr", 0) or 0
    vq        = voucher_data.get("cv_processing", {}).get("quality_label", "")
    rq        = receipt_data.get("cv_processing", {}).get("quality_label", "")
    sig_ok    = "signature" not in str(v_missing).lower()

    blocking = []
    if v_amount and r_amount and abs(v_amount - r_amount) >= 0.01:
        blocking.append(f"Amount mismatch — voucher RM {v_amount:.2f} vs receipt RM {r_amount:.2f}")
    if not sig_ok:
        blocking.append("Voucher signature missing — get it signed before submitting")
    if v_missing:
        blocking.append(f"Voucher missing: {', '.join(v_missing)}")
    if r_missing:
        blocking.append(f"Receipt missing: {', '.join(r_missing)}")
    if "blur" in vq.lower() or "poor" in vq.lower():
        blocking.append("Voucher image quality poor — retake photo")
    if "blur" in rq.lower() or "poor" in rq.lower():
        blocking.append("Receipt image quality poor — retake photo")
    return blocking


def format_cv_report(data: dict, doc_type: str = "document") -> str:
    cv         = data.get("cv_processing", {})
    fields     = data.get("extracted_fields", {})
    missing    = data.get("missing_fields", [])
    status     = data.get("status", "Needs Review")
    score      = data.get("readiness_score", 0)
    checklist  = data.get("ai_checklist", [])
    risk_flags = data.get("ai_risk_flags", [])
    conf       = data.get("field_confidence", {})
    blur       = cv.get("blur_score", 0)
    brightness = cv.get("brightness", 0)
    steps      = cv.get("preprocessing", [])
    steps_text = "\n".join(f"   {i+1}. {s}" for i, s in enumerate(steps))
    warnings   = ", ".join(cv.get("quality_warnings", [])) or "None"
    status_lbl = "READY TO SUBMIT" if status == "Ready to Submit" else "NEEDS REVIEW"

    report = (
        f"CV PIPELINE REPORT — {doc_type.upper()}\n"
        "==========================\n\n"
        "A. Image Preprocessing (OpenCV)\n"
        f"{steps_text}\n\n"
        "B. Image Quality Assessment\n"
        f"   Blur score  : {blur:.1f} - {'Sharp' if blur > 100 else 'Blurry'}\n"
        f"   Brightness  : {brightness:.1f} - {'Good' if 50 < brightness < 220 else 'Check lighting'}\n"
        f"   OCR engine  : {cv.get('ocr_engine', 'tesseract').upper()}\n"
        f"   Quality     : {cv.get('quality_label', 'Unknown')}\n"
        f"   Warnings    : {warnings}\n\n"
        "C. OCR Text Extraction (Tesseract)\n"
        f"   Merchant    : {fields.get('merchant', 'Not found')} [{conf.get('merchant', '?')}]\n"
        f"   Date        : {fields.get('date', 'Not found')} [{conf.get('date', '?')}]\n"
        f"   Amount      : {fields.get('amount_display', 'Not found')} [{conf.get('amount_myr', '?')}]\n"
        f"   Tax/SST     : {fields.get('tax_display', 'N/A')}\n"
        f"   Payment     : {fields.get('payment_method', 'Not found')}\n"
        f"   Receipt No  : {fields.get('receipt_no', 'Not found')}\n"
        f"   Category    : {fields.get('category', 'Not found')}\n\n"
        "D. Field Completeness Check\n"
        f"   Missing     : {', '.join(missing) if missing else 'None'}\n"
        f"   Confidence  : {fields.get('confidence', 'Unknown')}\n"
        f"   Readiness   : {score}%\n\n"
        "==========================\n"
        f"STATUS: {status_lbl}\n"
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
    v = voucher_data.get("extracted_fields", {})
    r = receipt_data.get("extracted_fields", {})
    v_amount = v.get("amount_myr", 0) or 0
    r_amount = r.get("amount_myr", 0) or 0
    diff     = abs(v_amount - r_amount)
    match_ok = diff < 0.01 and v_amount and r_amount
    match_result = "PASS" if match_ok else f"FAIL — difference: RM {diff:.2f}"
    v_missing = voucher_data.get("missing_fields", [])
    r_missing = receipt_data.get("missing_fields", [])
    sig_ok    = "signature" not in str(v_missing).lower()
    blocking  = get_blocking_issues(voucher_data, receipt_data)
    status    = "READY TO SUBMIT" if not blocking else "NEEDS REVIEW"

    report = (
        "PETTY CASH CLAIM CHECK REPORT\n"
        "==============================\n\n"
        "VOUCHER\n"
        f"   Date         : {v.get('date', 'Not found')}\n"
        f"   Claimed Amt  : {v.get('amount_display', 'Not found')}\n"
        f"   Purpose      : {v.get('description', v.get('category', 'Not found'))}\n"
        f"   Signature    : {'Found' if sig_ok else 'Not found'}\n"
        f"   Quality      : {voucher_data.get('cv_processing', {}).get('quality_label', 'Unknown')}\n\n"
        "RECEIPT\n"
        f"   Merchant     : {r.get('merchant', 'Not found')}\n"
        f"   Date         : {r.get('date', 'Not found')}\n"
        f"   Receipt Amt  : {r.get('amount_display', 'Not found')}\n"
        f"   Tax/SST      : {r.get('tax_display', 'N/A')}\n"
        f"   Payment      : {r.get('payment_method', 'Not found')}\n"
        f"   Quality      : {receipt_data.get('cv_processing', {}).get('quality_label', 'Unknown')}\n\n"
        "AMOUNT MATCH\n"
        f"   Voucher      : RM {v_amount:.2f}\n"
        f"   Receipt      : RM {r_amount:.2f}\n"
        f"   Result       : {match_result}\n\n"
        "==============================\n"
        f"FINAL STATUS: {status}\n"
        "==============================\n"
    )
    if blocking:
        report += "\nISSUES TO FIX:\n"
        for i, issue in enumerate(blocking, 1):
            report += f"{i}. {issue}\n"
    else:
        report += (
            "\nWHAT TO DO NEXT\n"
            "1. Attach receipt to petty cash voucher\n"
            "2. Submit to treasurer or admin for final approval\n"
            "3. Use /export to download CSV record\n"
        )
    report += "\nWarning: For human review only. This assistant does not approve claims."
    return report.strip()


async def ask_hermes(cv_json: dict, context_note: str = "") -> str:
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
            headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
            json={"model": "google/gemma-3-27b-it:free", "messages": [{"role": "user", "content": prompt}]},
            timeout=30
        )
        result = response.json()
        return result["choices"][0]["message"]["content"]


async def send_annotated(update, data: dict, label: str):
    annotated = data.get("annotated_image")
    if annotated and Path(annotated).exists():
        with open(annotated, "rb") as f:
            await update.message.reply_photo(
                photo=InputFile(f),
                caption=f"Annotated image — {label} | Green: high | Amber: medium | Red: low confidence"
            )


async def send_report_card(update, context, voucher_data: dict, receipt_data: dict):
    """Generate PNG report card and send to Telegram"""
    try:
        import importlib.util, sys as _sys
        _spec = importlib.util.spec_from_file_location('report_card', str(PROJECT_DIR / 'report_card.py'))
        _rc = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_rc)
        generate_report_card = _rc.generate_report_card
    except ImportError:
        # report_card.py not in path — skip silently
        return

    blocking = get_blocking_issues(voucher_data, receipt_data)
    pair_status = "Ready to Submit" if not blocking else "Needs Review"
    next_steps = (
        ["Attach receipt to voucher", "Submit to treasurer", "Use /export for CSV record"]
        if not blocking else []
    )

    try:
        card_bytes = generate_report_card(
            voucher_data, receipt_data, pair_status, blocking, next_steps
        )
        await update.message.reply_photo(
            photo=InputFile(io.BytesIO(card_bytes), filename="claim_report.png"),
            caption=f"Claim Check Report — {pair_status.upper()}\nFor human review only."
        )
    except Exception as e:
        await update.message.reply_text(f"Report card error: {e}")

    # Save to session
    r_fields = receipt_data.get("extracted_fields", {})
    claims = context.user_data.get("claims", [])
    claims.append({
        "voucher": voucher_data,
        "receipt": receipt_data,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "merchant": r_fields.get("merchant", "Unknown"),
        "amount": r_fields.get("amount_myr", 0) or 0,
        "amount_display": r_fields.get("amount_display", "RM ?"),
        "status": pair_status,
    })
    context.user_data["claims"] = claims
    context.user_data["current_voucher"] = voucher_data
    context.user_data["current_receipt"] = receipt_data

    # Hermes recommendation
    try:
        hermes_reply = await ask_hermes(
            {"voucher": voucher_data, "receipt": receipt_data, "status": pair_status},
            "A user submitted a petty cash voucher and receipt pair for checking."
        )
        await update.message.reply_text(f"Hermes Recommendation:\n\n{hermes_reply}")
    except Exception:
        pass

    await update.message.reply_text(
        f"Pair check complete — {pair_status}\n"
        "Use /check for verdict | /claim for summary | /export for CSV"
    )


async def process_single_image(update, context, doc_type: str) -> dict:
    photo = update.message.photo[-1]
    file  = await context.bot.get_file(photo.file_id)
    temp_dir   = PROJECT_DIR / "temp" / "telegram_input"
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
    return run_cv_pipeline(str(image_path))


async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle single image — voucher first, then receipt"""
    user_id = update.effective_user.id
    if ALLOWED and user_id not in ALLOWED:
        await update.message.reply_text("Access denied.")
        return

    # Skip if this is part of an album — handled by handle_album
    if update.message.media_group_id:
        await handle_album(update, context)
        return

    state = context.user_data.get("state", STATE_IDLE)

    if state == STATE_VOUCHER:
        # Second image in this session -- but classify by content, not just
        # sequence. The previous version hardcoded doc_type="receipt" here
        # purely because it was the second image sent, which mislabeled a
        # second voucher (e.g. sent by mistake, or session state left over
        # from an earlier test) as a receipt regardless of its actual
        # content.
        await update.message.reply_text("Processing second image...")
        data = await process_single_image(update, context, "document")
        if "error" in data:
            await update.message.reply_text(f"CV pipeline error:\n{data['error']}")
            return

        doc_type = data.get("document_type", "receipt")
        report = format_cv_report(data, doc_type)
        await update.message.reply_text(report)
        await send_annotated(update, data, doc_type.title())

        if doc_type == "voucher":
            # Got a second voucher instead of the expected receipt -- don't
            # silently pair it as if it were the receipt.
            await update.message.reply_text(
                "This also looks like a voucher, not a receipt. "
                "Send the RECEIPT image to complete the pair."
            )
            context.user_data["current_voucher"] = data
            context.user_data["state"] = STATE_VOUCHER
            return

        voucher_data = context.user_data.get("current_voucher", {})
        pair_report  = format_pair_check(voucher_data, data)
        await update.message.reply_text(pair_report)

        await send_report_card(update, context, voucher_data, data)
        context.user_data["state"] = STATE_IDLE
        return

    # First image in this session -- classify by content rather than
    # assuming voucher just because it arrived first.
    await update.message.reply_text("Processing image...")
    data = await process_single_image(update, context, "document")
    if "error" in data:
        await update.message.reply_text(f"CV pipeline error:\n{data['error']}")
        return

    doc_type = data.get("document_type", "voucher")
    report = format_cv_report(data, doc_type)
    await update.message.reply_text(report)
    await send_annotated(update, data, doc_type.title())

    if doc_type == "receipt":
        # Got a receipt first, before any voucher -- store it and wait for
        # the voucher rather than mislabeling it.
        context.user_data["current_receipt"] = data
        await update.message.reply_text(
            "This looks like a receipt, not a voucher. "
            "Send the VOUCHER image to complete the pair, or send both as an album."
        )
        return

    try:
        hermes_reply = await ask_hermes(data, "A user submitted a petty cash voucher image.")
        await update.message.reply_text(f"Hermes:\n\n{hermes_reply}")
    except Exception:
        pass

    context.user_data["current_voucher"] = data
    context.user_data["state"] = STATE_VOUCHER
    await update.message.reply_text(
        "Voucher processed. Now send the supporting RECEIPT image.\n"
        "Tip: You can also send BOTH images at once as an album."
    )


async def handle_album(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle album — 2 images sent at once = voucher + receipt"""
    user_id = update.effective_user.id
    if ALLOWED and user_id not in ALLOWED:
        return

    group_id = update.message.media_group_id
    groups   = context.user_data.setdefault("album_groups", {})

    if group_id not in groups:
        groups[group_id] = []
    groups[group_id].append(update.message.photo[-1])

    if len(groups[group_id]) < 2:
        return  # Wait for second image to arrive

    photos = groups[group_id][:2]
    del groups[group_id]

    await update.message.reply_text(
        "Album received (2 images). Processing as voucher + receipt pair..."
    )

    results = []
    labels_found = []
    for i, photo in enumerate(photos):
        file  = await context.bot.get_file(photo.file_id)
        temp_dir   = PROJECT_DIR / "temp" / "telegram_input"
        temp_dir.mkdir(parents=True, exist_ok=True)
        image_path = temp_dir / f"img_{photo.file_unique_id}.jpg"
        await file.download_to_drive(str(image_path))

        await update.message.reply_text(
            f"Running CV pipeline on image {i+1}/2...\n"
            "- OpenCV preprocessing\n- Tesseract OCR\n- Field completeness check"
        )
        data = run_cv_pipeline(str(image_path))
        if "error" in data:
            await update.message.reply_text(f"CV error on image {i+1}: {data['error']}")
            return

        # Use the document_type already determined by hermes_bridge.py,
        # which classifies from actual OCR text content. The gateway's own
        # classify_document(data) re-derived a guess from the *serialized
        # JSON* of the result, which meant key names like "receipt_no" and
        # "description" (present on every payload regardless of content,
        # since they're schema field names) biased the score toward
        # "receipt" even for genuine vouchers. That caused the CV Pipeline
        # Report to disagree with the Pair Check report on the very same
        # data.
        doc_type = data.get("document_type", classify_document(data))
        labels_found.append(doc_type) 
        await update.message.reply_text(f"Image {i+1}/2 identified as: {doc_type.upper()}")

        report = format_cv_report(data, doc_type)
        await update.message.reply_text(report)
        await send_annotated(update, data, doc_type.title())
        results.append((doc_type, data))

    # Sort results so voucher is always first, receipt second
    voucher_results = [(t,d) for t,d in results if t == "voucher"]
    receipt_results = [(t,d) for t,d in results if t == "receipt"]

    if not voucher_results or not receipt_results:
        # Both classified same type — use order (first=voucher, second=receipt)
        await update.message.reply_text(
            "Note: Could not distinguish voucher from receipt automatically.\n"
            "Treating first image as voucher and second as receipt."
        )
        voucher_data = results[0][1]
        receipt_data = results[1][1]
    else:
        voucher_data = voucher_results[0][1]
        receipt_data = receipt_results[0][1]
    pair_report = format_pair_check(voucher_data, receipt_data)
    await update.message.reply_text(pair_report)
    await send_report_card(update, context, voucher_data, receipt_data)
    context.user_data["state"] = STATE_IDLE


async def handle_check(update: Update, context: ContextTypes.DEFAULT_TYPE):
    voucher = context.user_data.get("current_voucher")
    receipt = context.user_data.get("current_receipt")
    if not voucher and not receipt:
        await update.message.reply_text("No documents processed yet. Send a voucher image first.")
        return
    if voucher and not receipt:
        await update.message.reply_text("Voucher received but receipt is missing. Send the receipt image.")
        return
    await update.message.reply_text(format_pair_check(voucher, receipt))


async def handle_claim(update: Update, context: ContextTypes.DEFAULT_TYPE):
    voucher = context.user_data.get("current_voucher")
    receipt = context.user_data.get("current_receipt")
    if not voucher or not receipt:
        await update.message.reply_text("No complete claim pair. Send voucher then receipt image.")
        return
    v = voucher.get("extracted_fields", {})
    r = receipt.get("extracted_fields", {})
    v_amt = v.get("amount_myr", 0) or 0
    r_amt = r.get("amount_myr", 0) or 0
    match = "MATCH" if abs(v_amt - r_amt) < 0.01 else "MISMATCH"
    summary = (
        "CLAIM SUMMARY\n"
        "==============================\n"
        f"Checked : {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
        "VOUCHER\n"
        f"   Date    : {v.get('date','Not found')}\n"
        f"   Amount  : {v.get('amount_display','Not found')}\n"
        f"   Purpose : {v.get('description', v.get('category','Not found'))}\n\n"
        "RECEIPT\n"
        f"   Merchant: {r.get('merchant','Not found')}\n"
        f"   Date    : {r.get('date','Not found')}\n"
        f"   Amount  : {r.get('amount_display','Not found')}\n"
        f"   Tax/SST : {r.get('tax_display','N/A')}\n"
        f"   Payment : {r.get('payment_method','Not found')}\n"
        f"   Category: {r.get('category','Not found')}\n\n"
        f"AMOUNT MATCH : {match}\n"
        f"   Voucher  : RM {v_amt:.2f}\n"
        f"   Receipt  : RM {r_amt:.2f}\n\n"
        f"STATUS : {receipt.get('status','Needs Review').upper()}\n"
        "==============================\n"
        "Warning: For human review only."
    )
    await update.message.reply_text(summary)


async def handle_summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    claims = context.user_data.get("claims", [])
    if not claims:
        await update.message.reply_text("No claims this session. Send a voucher image to start.")
        return
    float_amt = context.user_data.get("float", 0)
    total     = sum(c.get("amount", 0) for c in claims)
    lines     = ["SESSION SUMMARY\n" + "="*30]
    for i, c in enumerate(claims, 1):
        icon = "OK" if c.get("status") == "Ready to Submit" else "!!"
        lines.append(f"{i}. [{icon}] {c.get('merchant','Unknown')}\n"
                     f"   {c.get('amount_display','RM ?')} — {c.get('timestamp','')}")
    lines.append(f"\n{'='*30}\nTotal claimed : RM {total:.2f}")
    if float_amt:
        lines.append(f"Float amount  : RM {float_amt:.2f}")
        lines.append(f"Remaining     : RM {float_amt - total:.2f}")
    lines.append("Use /export to download CSV")
    await update.message.reply_text("\n".join(lines))


async def handle_export(update: Update, context: ContextTypes.DEFAULT_TYPE):
    claims = context.user_data.get("claims", [])
    if not claims:
        await update.message.reply_text("No claims to export.")
        return
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["No","Timestamp","Merchant","Date","Amount (RM)","Tax/SST","Payment","Category","Status","Missing Fields"])
    for i, c in enumerate(claims, 1):
        r = c.get("receipt", {}).get("extracted_fields", {})
        missing = c.get("receipt", {}).get("missing_fields", [])
        writer.writerow([i, c.get("timestamp",""), r.get("merchant",""), r.get("date",""),
                         r.get("amount_myr",""), r.get("tax_myr",""), r.get("payment_method",""),
                         r.get("category",""), c.get("status",""), "; ".join(missing)])
    output.seek(0)
    fname = f"petty_cash_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    await update.message.reply_document(
        document=InputFile(io.BytesIO(output.getvalue().encode("utf-8")), filename=fname),
        caption="Petty cash claims export. For human review and record-keeping only."
    )


async def handle_float(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if not args:
        current = context.user_data.get("float", 0)
        await update.message.reply_text(f"Current float: RM {current:.2f}\nUsage: /float <amount>")
        return
    try:
        context.user_data["float"] = float(args[0])
        await update.message.reply_text(f"Petty cash float set to RM {float(args[0]):.2f}")
    except ValueError:
        await update.message.reply_text("Invalid amount. Example: /float 200")


async def handle_reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Session cleared. Send a voucher image to start.")


async def handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "PettyCash Check — CV Skill\n"
        "================================\n"
        "HOW TO USE\n\n"
        "Option 1 — Step by step:\n"
        "1. Send VOUCHER image\n"
        "2. Send RECEIPT image\n"
        "3. Get CV report + annotated image + PNG report card\n\n"
        "Option 2 — Album (faster):\n"
        "Select both images and send as album in one message\n"
        "Bot processes both together automatically\n\n"
        "COMMANDS\n"
        "/check   — Go/no-go verdict\n"
        "/claim   — Full claim summary\n"
        "/summary — All claims this session\n"
        "/export  — Download CSV record\n"
        "/float <amount> — Set petty cash float\n"
        "/reset   — Clear session\n\n"
        "Warning: For human review only. Never approves claims."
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
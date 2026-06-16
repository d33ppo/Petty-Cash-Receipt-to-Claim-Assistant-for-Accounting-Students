from __future__ import annotations

from pathlib import Path

from requests import session
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters

from config import load_settings
from extraction.llm_client import build_llm_client
from extraction.status import compute_claim_status
from extraction.voucher import looks_like_receipt_not_voucher, looks_like_voucher_not_receipt
from processor import process_receipt_image, process_voucher_image
from reports.charts import category_totals, generate_spending_chart
from reports.dashboard import generate_dashboard_html
from reports.export_csv import export_claims_csv
from session_store import SessionStore


settings = load_settings()
session_store = SessionStore(settings.temp_dir)


START_TEXT = """Petty Cash Receipt-to-Claim Assistant

Send receipt or petty cash voucher images and I will:
- check image quality
- preprocess the image with OpenCV
- run OCR
- extract claim fields for human review
- use AI for explanation and review guidance after OCR
- prepare CSV-ready petty cash rows

Commands:
/float - set the session petty cash float amount
/summary - summarize current session receipts
/dashboard - export a visual HTML dashboard with insights
/export - export CSV
/check - pre-submission go/no-go decision
/claim - bundle all receipts into a submission packet (CSV + chart + dashboard)
/reset - clear this session
/help - show help

I do not approve claims automatically and I will mark uncertain fields as Needs review."""


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(START_TEXT)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(START_TEXT)


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    session_store.reset(chat_id, retain_files=settings.retain_receipts)
    await update.message.reply_text("Session cleared. Send a new receipt image when ready.")


async def set_float(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    session = session_store.get(chat_id)
    if not context.args:
        await update.message.reply_text("Usage: /float <amount>")
        return

    try:
        amount = float(context.args[0])
    except ValueError:
        await update.message.reply_text("Float amount must be a number, for example /float 100.00")
        return

    session_store.set_starting_float(chat_id, amount)
    await update.message.reply_text(f"Starting float set to RM {amount:.2f}.")


async def summary(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    session = session_store.get(chat_id)
    if not session.receipts:
        await update.message.reply_text("No receipts in this session yet. Send a receipt image first.")
        return

    total_amount = sum(receipt.claim.amount_myr or 0 for receipt in session.receipts)
    remaining_balance = compute_remaining_balance(session.starting_float, total_amount)
    totals = category_totals(session.receipts)
    missing = sorted({field for receipt in session.receipts for field in receipt.claim.missing_fields})

    receipt_lines = []
    for i, r in enumerate(session.receipts, 1):
        score = r.claim.readiness_score(r.quality.warnings)
        label = r.claim.readiness_label(score)
        merchant = r.claim.merchant[:25] if r.claim.merchant != "Needs review" else "Unknown merchant"
        icon = "✅" if score >= 80 else "⚠️"
        receipt_lines.append(f"  {i}. {merchant} — {score}% {icon} {label}")

    category_lines = [f"  {category}: RM {amount:.2f}" for category, amount in totals.items()] or ["  No amounts detected"]

    text = (
        f"📋 Claim Batch Summary\n"
        f"{len(session.receipts)} receipts | RM {total_amount:.2f} total\n"
        f"Starting float: {float_display(session.starting_float)}\n"
        f"Remaining balance: {remaining_display(session.starting_float, remaining_balance)}\n\n"
        f"Submission status:\n" + "\n".join(receipt_lines) + "\n\n"
        f"Category breakdown:\n" + "\n".join(category_lines) + "\n\n"
        f"Use /check for go/no-go decision | /claim for full packet\n"
    )

    insights = session_store.get_insights(chat_id)
    top = insights.get("top_category", "None")
    top_n = insights.get("category_counts", {}).get(top, 0) if top != "None" else 0
    total_count = len(session.receipts)
    if top_n > 1:
        text += f"\nPattern flag: {top_n} of {total_count} receipts are '{top}'. Check your policy cap before submitting."
    if insights.get("missing_field_count", 0) > 0:
        text += f"\nAttention: {insights['missing_field_count']} receipt(s) have missing fields — resolve before submission."
    if insights.get("duplicate_dates"):
        text += f"\nDuplicate dates detected: {', '.join(insights['duplicate_dates'])} — verify these are separate purchases."

    await update.message.reply_text(text)

    chart_path = generate_spending_chart(session.receipts, session.output_dir / "category_spending.png")
    if chart_path:
        with open(chart_path, "rb") as chart:
            await update.message.reply_photo(photo=chart, caption="Category spending summary")


async def export(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    session = session_store.get(chat_id)
    if not session.receipts:
        await update.message.reply_text("No receipts to export yet.")
        return

    csv_path = export_claims_csv(session.receipts, session.output_dir / "petty_cash_claims.csv")
    with open(csv_path, "rb") as file:
        await update.message.reply_document(document=file, filename="petty_cash_claims.csv")

async def claim_packet(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    session = session_store.get(chat_id)
    if not session.receipts:
        await update.message.reply_text("No receipts in this session yet. Send receipt images first.")
        return

    await update.message.chat.send_action(ChatAction.UPLOAD_DOCUMENT)
    total_amount = sum(r.claim.amount_myr or 0 for r in session.receipts)
    needs_review = sum(1 for r in session.receipts if r.claim.missing_fields)

    await update.message.reply_text(
        f"Preparing claim packet...\n"
        f"{len(session.receipts)} receipts | RM {total_amount:.2f} total | {needs_review} item(s) need review"
    )

    csv_path = export_claims_csv(session.receipts, session.output_dir / "petty_cash_claims.csv")
    with open(csv_path, "rb") as f:
        await update.message.reply_document(document=f, filename="petty_cash_claims.csv")

    chart_path = generate_spending_chart(session.receipts, session.output_dir / "category_spending.png")
    if chart_path:
        with open(chart_path, "rb") as f:
            await update.message.reply_photo(photo=f, caption="Category spending chart")

    ai_insights = build_llm_client(settings).generate_dashboard_insights(session.receipts)
    dashboard_path = generate_dashboard_html(
        session.receipts,
        session.output_dir / "petty_cash_dashboard.html",
        starting_float=session.starting_float,
        ai_insights=ai_insights,
    )
    with open(dashboard_path, "rb") as f:
        await update.message.reply_document(
            document=f,
            filename="petty_cash_dashboard.html",
            caption="Full dashboard report",
        )

async def dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    session = session_store.get(chat_id)
    if not session.receipts:
        await update.message.reply_text("No receipts in this session yet. Send receipt images first, then use /dashboard.")
        return

    await update.message.chat.send_action(ChatAction.UPLOAD_DOCUMENT)
    ai_insights = build_llm_client(settings).generate_dashboard_insights(session.receipts)
    dashboard_path = generate_dashboard_html(
        session.receipts,
        session.output_dir / "petty_cash_dashboard.html",
        starting_float=session.starting_float,
        ai_insights=ai_insights,
    )
    with open(dashboard_path, "rb") as file:
        await update.message.reply_document(
            document=file,
            filename="petty_cash_dashboard.html",
            caption="Visual dashboard with spending diagrams, review status, and plain-language insights.",
        )


def compute_remaining_balance(starting_float: float | None, total_claimed_amount: float) -> float | None:
    if starting_float is None:
        return None
    return starting_float - total_claimed_amount


def float_display(starting_float: float | None) -> str:
    return f"RM {starting_float:.2f}" if starting_float is not None else "Set starting float with /float <amount>"


def remaining_display(starting_float: float | None, remaining_balance: float | None) -> str:
    if starting_float is None or remaining_balance is None:
        return "Set starting float with /float <amount>"
    return f"RM {remaining_balance:.2f}"


async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    chat_id = update.effective_chat.id
    session = session_store.get(chat_id)
    await message.chat.send_action(ChatAction.UPLOAD_PHOTO)
    media_group_id = message.media_group_id
    claims_voucher_slot = False
    if session.expecting_voucher:
        if media_group_id is None or media_group_id != getattr(session, "_voucher_claimed_group", None):
            claims_voucher_slot = True
            session.expecting_voucher = False
            if media_group_id is not None:
                session._voucher_claimed_group = media_group_id

    if claims_voucher_slot:
        try:
            image_path = await download_image(update, context, session.image_dir)
        except ValueError as exc:
            await message.reply_text(str(exc))
            return
        await message.reply_text("Processing voucher image...")
        try:
            voucher_result = process_voucher_image(image_path, session.output_dir, settings)
        except Exception as exc:
            await message.reply_text(f"Could not process this voucher: {exc}")
            return
        ocr_text = voucher_result.get("ocr_text", "")
        if looks_like_receipt_not_voucher(ocr_text):
            await message.reply_text(
                "⚠️ This looks like a receipt, not a petty cash voucher. "
                "Please send a photo of the voucher form, or use /voucher <amount> to type the amount instead."
            )
            return
        voucher_amount = voucher_result.get("voucher_amount")
        if voucher_amount is None:
            hint = ""
            quality = voucher_result.get("quality")
            if quality and quality.warnings:
                hint = " Possible cause: " + ", ".join(quality.warnings) + "."
            await message.reply_text(
                "Could not detect an amount on the voucher." + hint +
                " Try /voucher <amount> instead, or a clearer photo."
            )
            return
        receipt = session.receipts[-1]
        signature_present = None
        if receipt.status:
            signature_check = receipt.status.get("signature_check")
            if isinstance(signature_check, dict):
                signature_present = signature_check.get("signature_present")
        receipt.status = compute_claim_status(
            receipt.claim,
            receipt.quality,
            voucher_amount=voucher_amount,
            signature_present=signature_present,
        )
        await message.reply_text(f"Voucher amount detected: RM {voucher_amount:.2f}")
        await message.reply_text(format_receipt_result(receipt))
        return

    try:
        image_path = await download_image(update, context, session.image_dir)
    except ValueError as exc:
        await message.reply_text(str(exc))
        return

    await message.reply_text("Processing receipt image...")
    try:
        result = process_receipt_image(image_path, session.output_dir, settings)
    except Exception as exc:
        await message.reply_text(f"Could not process this receipt: {exc}")
        return

    ocr_text = getattr(result, "ocr_text", "") or ""
    if looks_like_voucher_not_receipt(ocr_text):
        await message.reply_text(
            "⚠️ This looks like a petty cash voucher, not a receipt. "
            "If you meant to submit a voucher for matching, use /voucher_image first, then send this photo."
        )
        return

    session_store.add_receipt(chat_id, result)
    summary_message = await message.reply_text(format_receipt_result(result))
    session_store.link_receipt_message(chat_id, summary_message.message_id, len(session.receipts) - 1)

    if result.annotated_image_path and Path(result.annotated_image_path).exists():
        with open(result.annotated_image_path, "rb") as annotated:
            fc = result.claim.field_confidence
            found = [k for k, v in fc.items() if v == "high"]
            missing_fc = [k for k, v in fc.items() if v == "missing"]
            found_str = ", ".join(found).title() if found else "None detected"
            missing_str = ", ".join(missing_fc).title() if missing_fc else "None"
            caption = (
                f"OCR found: {found_str}\n"
                f"Not found: {missing_str}\n"
                f"Green = high confidence  Amber = medium  Red = low"
            )
            await message.reply_photo(photo=annotated, caption=caption)

    if result.quality.warnings:
        await message.reply_text("Image quality warning:\n" + "\n".join(f"- {item}" for item in result.quality.warnings))


async def download_image(update: Update, context: ContextTypes.DEFAULT_TYPE, image_dir: Path) -> Path:
    message = update.message
    image_dir.mkdir(parents=True, exist_ok=True)

    if message.photo:
        photo = message.photo[-1]
        telegram_file = await context.bot.get_file(photo.file_id)
        image_path = image_dir / f"{photo.file_unique_id}.jpg"
        await telegram_file.download_to_drive(custom_path=image_path)
        return image_path

    document = message.document
    if document and document.mime_type and document.mime_type.startswith("image/"):
        telegram_file = await context.bot.get_file(document.file_id)
        suffix = Path(document.file_name or "receipt.jpg").suffix or ".jpg"
        image_path = image_dir / f"{document.file_unique_id}{suffix}"
        await telegram_file.download_to_drive(custom_path=image_path)
        return image_path

    raise ValueError("Please send a receipt photo or image document.")


def format_receipt_result(result) -> str:
    claim = result.claim
    readiness_score = claim.readiness_score(result.quality.warnings)
    progress_blocks = max(0, min(10, round(readiness_score / 10)))
    readiness_bar = "█" * progress_blocks + "░" * (10 - progress_blocks)
    status = getattr(result, "status", None) or compute_claim_status(claim, result.quality)
    reasons = status.get("reasons", [])
    missing_fields = ", ".join(claim.missing_fields) if claim.missing_fields else "None"
    verified_fields = [
        field
        for field, value in (
            ("merchant", claim.merchant),
            ("date", claim.date),
            ("amount", claim.amount_display()),
            ("tax", claim.tax_display()),
            ("category", claim.category),
            ("quality", result.quality.label),
            ("confidence", claim.confidence),
        )
        if value != "Needs review" and value != "Not visible"
    ]
    verified_line = ", ".join(verified_fields) if verified_fields else "None"
    reasons_block = "\n".join(f"- {reason}" for reason in reasons)
    receipt_summary_lines = [
        f"Merchant: {claim.merchant}",
        f"Date: {claim.date}",
        f"Total: {claim.amount_display()}",
        f"Tax: {claim.tax_display()}",
        f"Category: {claim.category}",
        f"Quality: {result.quality.label}",
        f"Confidence: {claim.confidence}",
        f"Missing fields: {missing_fields}",
        f"Status: {status.get('status', 'Needs Review')}",
        f"Voucher check: {status.get('voucher_result', 'Not checked yet')}",
    ]
    if reasons:
        receipt_summary_lines.append(f"Reasons:\n{reasons_block}")
    return (
        "Verdict card\n\n"
        f"{claim.merchant} | {claim.date} | {claim.amount_display()} | {claim.category}\n"
        f"Readiness: [{readiness_bar}] {readiness_score}% — {claim.readiness_label(readiness_score)}\n\n"
        + "\n".join(receipt_summary_lines)
        + "\n\n"
        "✓ Verified: "
        + verified_line
        + "\n\n💡 To check voucher match: send /voucher <amount>, or /voucher_image followed by a photo of the voucher"
        + "\n\n⚠️ This assistant prepares data for human review only. It does not approve or reject claims."
    )


async def voucher(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    chat_id = update.effective_chat.id
    if not message or not message.text:
        return

    parts = message.text.strip().split(maxsplit=1)
    if len(parts) != 2:
        await message.reply_text("Usage: /voucher <amount> — applies to your most recent receipt.")
        return

    try:
        voucher_amount = float(parts[1])
    except ValueError:
        await message.reply_text("Voucher amount must be a number, for example /voucher 12.50.")
        return

    replied_message = message.reply_to_message
    session = session_store.get(chat_id)
    if replied_message is not None:
        receipt = session_store.get_receipt_by_message(chat_id, replied_message.message_id)
    else:
        receipt = session.receipts[-1] if session.receipts else None
    if receipt is None:
        await message.reply_text("No receipts found. Send a receipt image first.")
        return
    if replied_message is not None:
        session_store.set_voucher_amount(chat_id, replied_message.message_id, voucher_amount)
    signature_present = None
    if receipt.status:
        signature_check = receipt.status.get("signature_check")
        if isinstance(signature_check, dict):
            signature_present = signature_check.get("signature_present")
    receipt.status = compute_claim_status(
        receipt.claim,
        receipt.quality,
        voucher_amount=voucher_amount,
        signature_present=signature_present,
    )
    await message.reply_text(format_receipt_result(receipt))

async def voucher_image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    chat_id = update.effective_chat.id
    session = session_store.get(chat_id)
    if not session.receipts:
        await message.reply_text("No receipts in this session yet. Send a receipt image first.")
        return
    session.expecting_voucher = True
    await message.reply_text("Send the voucher photo now. I'll extract the amount and compare it with your last receipt.")

async def check(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    session = session_store.get(chat_id)
    if not session.receipts:
        await update.message.reply_text("No receipts in this session yet. Send receipt images first.")
        return

    blocking = []
    non_blocking = []

    for i, r in enumerate(session.receipts, 1):
        merchant = r.claim.merchant[:20] if r.claim.merchant != "Needs review" else f"Receipt {i}"
        for field in r.claim.missing_fields:
            blocking.append(f"  Receipt {i} ({merchant}): {field} missing")
        blocking_quality_flags = ("blurry", "low light", "low contrast", "low resolution", "possibly cropped")
        quality_blocks = [w for w in r.quality.warnings if any(flag in w.lower() for flag in blocking_quality_flags)]
        if quality_blocks:
            blocking.append(f"  Receipt {i} ({merchant}): image quality too low for audit — {quality_blocks[0]}")
        bright_flags = [w for w in r.quality.warnings if "bright" in w.lower()]
        if bright_flags:
            non_blocking.append(f"  Receipt {i} ({merchant}): very bright image — check photo lighting before submission")

    insights = session_store.get_insights(chat_id)
    if insights.get("duplicate_dates"):
        non_blocking.append(f"  {len(insights['duplicate_dates'])} duplicate date(s) detected — attach explanation note")
    if insights.get("top_category") != "None":
        top = insights["top_category"]
        top_n = insights.get("category_counts", {}).get(top, 0)
        if top_n > 1:
            non_blocking.append(f"  {top_n} receipts in '{top}' — verify policy cap")

    if blocking:
        status = "❌ NOT READY TO SUBMIT"
        action = "Fix the blocking issues above, then run /check again."
    else:
        status = "✅ READY TO SUBMIT"
        action = "Run /claim to generate your submission packet."

    blocking_block = "\n".join(blocking) if blocking else "  None"
    non_blocking_block = "\n".join(non_blocking) if non_blocking else "  None"

    await update.message.reply_text(
        f"📋 Pre-submission check\n\n"
        f"{status}\n\n"
        f"Blocking issues:\n{blocking_block}\n\n"
        f"Non-blocking notes:\n{non_blocking_block}\n\n"
        f"{action}"
    )

    if session.starting_float is not None:
        total_amount = sum(
            r.claim.amount_myr for r in session.receipts if r.claim.amount_myr is not None
        )
        remaining = session.starting_float - total_amount
        top_up = "⚠️ Top-up needed" if remaining < 0 else "✓ Float sufficient"
        await update.message.reply_text(
            f"Float tracker\n\n"
            f"Starting float: RM {session.starting_float:.2f}\n"
            f"Total claimed:  RM {total_amount:.2f}\n"
            f"Remaining:      RM {remaining:.2f}\n"
            f"{top_up}\n\n"
            f"Set or update with /float <amount>"
        )

def main() -> None:
    if not settings.telegram_bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is missing. Copy .env.example to .env and add your bot token.")

    app = ApplicationBuilder().token(settings.telegram_bot_token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("float", set_float))
    app.add_handler(CommandHandler("summary", summary))
    app.add_handler(CommandHandler("dashboard", dashboard))
    app.add_handler(CommandHandler("export", export))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(CommandHandler("voucher", voucher))
    app.add_handler(CommandHandler("voucher_image", voucher_image))
    app.add_handler(CommandHandler("check", check))
    app.add_handler(CommandHandler("claim", claim_packet))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, handle_image))
    app.run_polling()


if __name__ == "__main__":
    main()

from __future__ import annotations

from pathlib import Path

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters

from config import load_settings
from extraction.llm_client import build_llm_client
from processor import process_receipt_image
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
/summary - summarize current session receipts
/dashboard - export a visual HTML dashboard with insights
/export - export CSV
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


async def summary(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    session = session_store.get(chat_id)
    if not session.receipts:
        await update.message.reply_text("No receipts in this session yet. Send a receipt image first.")
        return

    total_amount = sum(receipt.claim.amount_myr or 0 for receipt in session.receipts)
    totals = category_totals(session.receipts)
    missing = sorted({field for receipt in session.receipts for field in receipt.claim.missing_fields})

    category_lines = [f"- {category}: RM {amount:.2f}" for category, amount in totals.items()] or ["- No amounts detected"]
    missing_lines = [f"- {field}" for field in missing] or ["- None"]
    text = (
        f"Session summary\n\n"
        f"Total receipts: {len(session.receipts)}\n"
        f"Total amount claimed: RM {total_amount:.2f}\n\n"
        f"Category breakdown:\n" + "\n".join(category_lines) + "\n\n"
        f"Missing field checklist:\n" + "\n".join(missing_lines) + "\n\n"
        f"Use /dashboard for a visual HTML report, or /export to receive the CSV claim table."
    )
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
        ai_insights=ai_insights,
    )
    with open(dashboard_path, "rb") as file:
        await update.message.reply_document(
            document=file,
            filename="petty_cash_dashboard.html",
            caption="Visual dashboard with spending diagrams, review status, and plain-language insights.",
        )


async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    chat_id = update.effective_chat.id
    session = session_store.get(chat_id)
    await message.chat.send_action(ChatAction.UPLOAD_PHOTO)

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

    session_store.add_receipt(chat_id, result)
    await message.reply_text(format_receipt_result(result))

    if result.annotated_image_path and Path(result.annotated_image_path).exists():
        with open(result.annotated_image_path, "rb") as annotated:
            await message.reply_photo(photo=annotated, caption="Annotated OCR/text regions")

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
    missing_lines = [f"- {field}" for field in claim.missing_fields] or ["- None"]
    checklist_lines = [f"- {item}" for item in claim.ai_review_checklist[:4]] or ["- Compare with original receipt"]
    risk_lines = [f"- {item}" for item in claim.ai_risk_flags[:3]]
    notes = "; ".join(claim.notes[:3]) if claim.notes else "Prepared for human review"
    risk_block = "\n\nAI review warnings:\n" + "\n".join(risk_lines) if risk_lines else ""
    return (
        "Receipt processed\n\n"
        f"Merchant/Payee: {claim.merchant}\n"
        f"Date: {claim.date}\n"
        f"Total: {claim.amount_display()}\n"
        f"Tax/SST: {claim.tax_display()}\n"
        f"Category: {claim.category}\n"
        f"Quality: {result.quality.label}\n"
        f"Confidence: {claim.confidence}\n\n"
        "Missing or uncertain fields:\n"
        + "\n".join(missing_lines)
        + "\n\n"
        f"AI suggested purpose: {claim.ai_suggested_purpose or claim.description}\n"
        f"AI category reason: {claim.ai_category_reason}\n"
        f"Student note: {claim.ai_student_explanation}\n\n"
        "AI review checklist:\n"
        + "\n".join(checklist_lines)
        + risk_block
        + "\n\n"
        "Suggested claim row:\n"
        "Date | Merchant/Payee | Description | Category | Amount (RM) | Tax/SST | Notes\n"
        f"{claim.date} | {claim.merchant} | {claim.description} | {claim.category} | "
        f"{claim.amount_myr if claim.amount_myr is not None else 'Needs review'} | "
        f"{claim.tax_myr if claim.tax_myr is not None else 'Not visible'} | {notes}"
    )


def main() -> None:
    if not settings.telegram_bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is missing. Copy .env.example to .env and add your bot token.")

    app = ApplicationBuilder().token(settings.telegram_bot_token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("summary", summary))
    app.add_handler(CommandHandler("dashboard", dashboard))
    app.add_handler(CommandHandler("export", export))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, handle_image))
    app.run_polling()


if __name__ == "__main__":
    main()

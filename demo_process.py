from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from config import load_settings
from extraction.llm_client import build_llm_client
from processor import process_receipt_image
from reports.charts import generate_spending_chart
from reports.dashboard import generate_dashboard_html
from reports.export_csv import export_claims_csv


def main() -> None:
    parser = argparse.ArgumentParser(description="Process one receipt image without Telegram.")
    parser.add_argument("image_path", help="Path to a receipt image, for example samples/sample_receipt.jpg")
    args = parser.parse_args()

    image_path = Path(args.image_path)
    fallback_ocr_text = sample_ocr_text() if image_path.as_posix().endswith("samples/sample_receipt.jpg") else None
    if not image_path.exists() and image_path.as_posix().endswith("samples/sample_receipt.jpg"):
        create_sample_receipt(image_path)
        print(f"Created demo sample image at {image_path}")
    elif not image_path.exists():
        raise SystemExit(
            f"Image not found: {image_path}\n"
            "Place a receipt photo at that path or run: python -m demo_process samples/sample_receipt.jpg"
        )

    settings = load_settings()
    output_dir = Path("temp") / "demo"
    result = process_receipt_image(image_path, output_dir, settings, fallback_ocr_text=fallback_ocr_text)
    dashboard_insights = build_llm_client(settings).generate_dashboard_insights([result])
    csv_path = export_claims_csv([result], output_dir / "demo_claim.csv")
    chart_path = generate_spending_chart([result], output_dir / "demo_chart.png")
    dashboard_path = generate_dashboard_html([result], output_dir / "demo_dashboard.html", ai_insights=dashboard_insights)

    claim = result.claim
    print("\nReceipt processed")
    print(f"Merchant/Payee: {claim.merchant}")
    print(f"Date: {claim.date}")
    print(f"Total: {claim.amount_display()}")
    print(f"Tax/SST: {claim.tax_display()}")
    print(f"Category: {claim.category}")
    print(f"Quality: {result.quality.label}")
    print(f"Confidence: {claim.confidence}")
    print(f"Missing fields: {', '.join(claim.missing_fields) or 'None'}")
    print(f"CSV: {csv_path}")
    print(f"Chart: {chart_path or 'No chart generated because no amount was detected'}")
    print(f"Dashboard: {dashboard_path}")
    print(f"Annotated image: {result.annotated_image_path}")


def create_sample_receipt(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (900, 1200), "white")
    draw = ImageDraw.Draw(image)
    try:
        title_font = ImageFont.truetype("arial.ttf", 42)
        body_font = ImageFont.truetype("arial.ttf", 32)
    except OSError:
        title_font = ImageFont.load_default()
        body_font = ImageFont.load_default()

    lines = [
        ("KEDAI ALAT TULIS MAJU", title_font),
        ("No. Resit: R-2026-0158", body_font),
        ("Tarikh: 19/05/2026", body_font),
        ("Payment: Tunai", body_font),
        ("", body_font),
        ("Pen Ballpoint x 5        RM 10.00", body_font),
        ("Paper A4                 RM 15.50", body_font),
        ("File Folder              RM  8.00", body_font),
        ("SST                      RM  1.98", body_font),
        ("JUMLAH RM                RM 35.48", title_font),
    ]
    y = 80
    for text, font in lines:
        draw.text((70, y), text, fill="black", font=font)
        y += 85
    image.save(path, quality=95)


def sample_ocr_text() -> str:
    return """KEDAI ALAT TULIS MAJU
No. Resit: R-2026-0158
Tarikh: 19/05/2026
Payment: Tunai
Pen Ballpoint x 5 RM 10.00
Paper A4 RM 15.50
File Folder RM 8.00
SST RM 1.98
JUMLAH RM RM 35.48"""


if __name__ == "__main__":
    main()

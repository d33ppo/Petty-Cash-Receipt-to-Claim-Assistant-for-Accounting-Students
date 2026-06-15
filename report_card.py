# -*- coding: utf-8 -*-
"""
report_card.py
Generates a clean PNG report card for petty cash claim check.
Status icons are drawn as vector shapes (not font glyphs) to avoid
missing-glyph "tofu" boxes for characters DejaVu doesn't cover.
"""
from PIL import Image, ImageDraw, ImageFont
import io
from datetime import datetime


def _fonts():
    base = "/usr/share/fonts/truetype/dejavu/"
    try:
        return {
            "title":  ImageFont.truetype(base + "DejaVuSans-Bold.ttf", 24),
            "header": ImageFont.truetype(base + "DejaVuSans-Bold.ttf", 17),
            "body":   ImageFont.truetype(base + "DejaVuSans.ttf", 15),
            "small":  ImageFont.truetype(base + "DejaVuSans.ttf", 13),
            "bold":   ImageFont.truetype(base + "DejaVuSans-Bold.ttf", 15),
            "mono":   ImageFont.truetype(base + "DejaVuSansMono.ttf", 13),
        }
    except Exception:
        d = ImageFont.load_default()
        return {k: d for k in ["title","header","body","small","bold","mono"]}

C = {
    "dark":     ( 6,  90, 130),
    "mid":      (28, 114, 147),
    "light":    (234, 244, 251),
    "white":    (255, 255, 255),
    "gold":     (200, 140,  20),
    "text":     ( 26,  46,  58),
    "muted":    (100, 130, 145),
    "green":    ( 39, 120,  70),
    "green_bg": (237, 247, 241),
    "green_bd": (100, 180, 130),
    "red":      (180,  40,  30),
    "red_bg":   (253, 237, 236),
    "red_bd":   (210, 100,  90),
    "warn":     (180, 100,  20),
    "warn_bg":  (254, 243, 225),
    "warn_bd":  (220, 160,  60),
    "gray":     (200, 215, 220),
    "gray_bg":  (248, 250, 252),
}


def _rrect(draw, xy, r, fill, outline=None, lw=1):
    draw.rounded_rectangle(xy, radius=r, fill=fill, outline=outline, width=lw)


def _status_icon(draw, x, y, ok):
    """Draw a small circled check / cross. Avoids relying on font glyph
    coverage for U+2713 / U+2717, which DejaVu renders as a tofu box."""
    color = C["green"] if ok else C["red"]
    size  = 14
    draw.ellipse([x, y + 1, x + size, y + 1 + size], outline=color, width=2)
    if ok:
        draw.line([(x + 3, y + 8), (x + 6, y + 11), (x + 11, y + 4)],
                  fill=color, width=2, joint="curve")
    else:
        draw.line([(x + 4, y + 4), (x + 11, y + 11)], fill=color, width=2)
        draw.line([(x + 11, y + 4), (x + 4, y + 11)], fill=color, width=2)


def _wrap_text(draw, text, font, max_width):
    """Greedy word-wrap. Returns a list of lines that each fit max_width."""
    words = str(text).split()
    if not words:
        return [""]
    lines, current = [], words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _row(draw, x, y, label, value, ok=True, fonts=None):
    """Single checklist row with icon, label, value."""
    vcol = C["text"] if ok else C["red"]
    _status_icon(draw, x, y + 2, ok)
    draw.text((x + 22, y), label, font=fonts["body"], fill=C["muted"])
    draw.text((x + 170, y), str(value), font=fonts["bold"], fill=vcol)
    return y + 24


def _row_wrapped(draw, x, y, label, value, max_width, ok=True, fonts=None, line_height=20):
    """Checklist row whose value can wrap across multiple lines.

    Returns the new y position after the row (including its lines).
    """
    vcol = C["text"] if ok else C["red"]
    _status_icon(draw, x, y + 2, ok)
    draw.text((x + 22, y), label, font=fonts["body"], fill=C["muted"])
    lines = _wrap_text(draw, value, fonts["bold"], max_width)
    for i, line in enumerate(lines):
        draw.text((x + 170, y + i * line_height), line, font=fonts["bold"], fill=vcol)
    return y + max(1, len(lines)) * line_height + 4


def _section_header(draw, x, y, w, text, fonts):
    draw.text((x, y), text, font=fonts["header"], fill=C["dark"])
    draw.line([(x, y+20), (x+w, y+20)], fill=C["gray"], width=1)
    return y + 28


def _numbered_lines(draw, items, font, max_width):
    """Word-wrap a numbered list. Returns (lines, indent_px) where lines is a
    list of (number, text, is_first_line_of_item) tuples ready to draw with a
    hanging indent so wrapped continuations line up under the text."""
    indent_px = draw.textlength("99.  ", font=font)
    lines = []
    for i, item in enumerate(items, 1):
        for j, line in enumerate(_wrap_text(draw, item, font, max_width - indent_px)):
            lines.append((i, line, j == 0))
    return lines, indent_px


def generate_report_card(
    voucher_data: dict,
    receipt_data: dict,
    pair_status: str,
    blocking_issues: list,
    next_steps: list,
) -> bytes:

    F  = _fonts()
    W  = 840
    PAD = 24
    img = Image.new("RGB", (W, 1300), C["white"])
    draw = ImageDraw.Draw(img)
    y = 0

    # ── Header ────────────────────────────────────────────────────────────────
    draw.rectangle([0, 0, W, 68], fill=C["dark"])
    draw.text((PAD, 12),  "PettyCash Check",                    font=F["title"], fill=C["white"])
    draw.text((PAD, 42),  "Computer Vision Claim Review Report", font=F["small"], fill=(180, 215, 230))
    ts = datetime.now().strftime("%d/%m/%Y  %H:%M")
    tsw = F["small"].getlength(ts)
    draw.text((W - tsw - PAD, 28), ts, font=F["small"], fill=(180, 215, 230))
    y = 68 + 12

    # ── Status badge ──────────────────────────────────────────────────────────
    is_ready   = pair_status == "Ready to Submit"
    b_fill     = C["green_bg"] if is_ready else C["warn_bg"]
    b_outline  = C["green_bd"] if is_ready else C["warn_bd"]
    b_text_col = C["green"]    if is_ready else C["warn"]
    b_text     = "READY TO SUBMIT" if is_ready else "NEEDS REVIEW"
    _rrect(draw, [PAD, y, W-PAD, y+44], 8, b_fill, b_outline, 2)
    bw = F["header"].getlength(b_text)
    draw.text(((W - bw)//2, y+12), b_text, font=F["header"], fill=b_text_col)
    y += 56

    # ── Two column: Voucher | Receipt ─────────────────────────────────────────
    col_w = (W - PAD*3) // 2
    lx    = PAD
    rx    = PAD*2 + col_w

    v  = voucher_data.get("extracted_fields", {})
    vm = voucher_data.get("missing_fields", [])
    vq = voucher_data.get("cv_processing", {}).get("quality_label", "Unknown")
    vb = voucher_data.get("cv_processing", {}).get("blur_score", 0)
    sig_ok = "signature" not in " ".join(vm).lower()

    r  = receipt_data.get("extracted_fields", {})
    rm = receipt_data.get("missing_fields", [])
    rq = receipt_data.get("cv_processing", {}).get("quality_label", "Unknown")
    rb = receipt_data.get("cv_processing", {}).get("blur_score", 0)

    v_purpose  = v.get("description", v.get("category", "N/A"))
    r_merchant = r.get("merchant", "Not found")

    # Long Purpose/Merchant values wrap onto extra lines, so size the boxes
    # to whichever column needs the most vertical room (instead of a fixed
    # 240px that text can spill out of).
    value_max_w   = col_w - 12 - 170 - 12
    purpose_lines  = _wrap_text(draw, v_purpose,  F["bold"], value_max_w)
    merchant_lines = _wrap_text(draw, r_merchant, F["bold"], value_max_w)
    base_col_h = 240
    extra_v = max(0, len(purpose_lines)  - 1) * 20
    extra_r = max(0, len(merchant_lines) - 1) * 20
    col_h   = base_col_h + max(extra_v, extra_r)

    # Voucher box
    _rrect(draw, [lx, y, lx+col_w, y+col_h], 8, C["gray_bg"], C["gray"], 1)
    cy = _section_header(draw, lx+12, y+10, col_w-24, "VOUCHER", F)

    cy = _row(draw, lx+12, cy, "Date",          v.get("date","Not found"),                    "date" not in " ".join(vm).lower(),   fonts=F)
    cy = _row(draw, lx+12, cy, "Amount",         v.get("amount_display","Not found"),           "amount" not in " ".join(vm).lower(), fonts=F)
    cy = _row_wrapped(draw, lx+12, cy, "Purpose", v_purpose, value_max_w, True, fonts=F)
    cy = _row(draw, lx+12, cy, "Signature",      "Found" if sig_ok else "Not found",            sig_ok, fonts=F)
    cy = _row(draw, lx+12, cy, "Image Quality",  vq,                                            "blur" not in vq.lower() and "poor" not in vq.lower(), fonts=F)
    cy = _row(draw, lx+12, cy, "OCR Engine",     "Tesseract",                                   True, fonts=F)
    cy = _row(draw, lx+12, cy, "Blur Score",     f"{vb:.0f}",                                   vb > 100, fonts=F)

    # Receipt box
    _rrect(draw, [rx, y, rx+col_w, y+col_h], 8, C["gray_bg"], C["gray"], 1)
    cy2 = _section_header(draw, rx+12, y+10, col_w-24, "RECEIPT", F)

    cy2 = _row_wrapped(draw, rx+12, cy2, "Merchant", r_merchant, value_max_w, "merchant" not in " ".join(rm).lower(), fonts=F)
    cy2 = _row(draw, rx+12, cy2, "Date",          r.get("date","Not found"),                 "date"     not in " ".join(rm).lower(), fonts=F)
    cy2 = _row(draw, rx+12, cy2, "Amount",         r.get("amount_display","Not found"),       "amount"   not in " ".join(rm).lower(), fonts=F)
    cy2 = _row(draw, rx+12, cy2, "Tax/SST",        r.get("tax_display","N/A"),                True, fonts=F)
    cy2 = _row(draw, rx+12, cy2, "Payment",        r.get("payment_method","Not found"),       "payment"  not in " ".join(rm).lower(), fonts=F)
    cy2 = _row(draw, rx+12, cy2, "Image Quality",  rq,                                        "blur" not in rq.lower() and "poor" not in rq.lower(), fonts=F)
    cy2 = _row(draw, rx+12, cy2, "Blur Score",     f"{rb:.0f}",                               rb > 100, fonts=F)

    y += col_h + 14

    # ── Amount comparison ─────────────────────────────────────────────────────
    v_amt   = v.get("amount_myr", 0) or 0
    r_amt   = r.get("amount_myr", 0) or 0
    diff    = abs(v_amt - r_amt)
    m_ok    = diff < 0.01 and v_amt and r_amt
    m_fill  = C["green_bg"] if m_ok else C["red_bg"]
    m_bd    = C["green_bd"] if m_ok else C["red_bd"]
    m_col   = C["green"]    if m_ok else C["red"]
    m_label = "AMOUNT MATCH -- PASS" if m_ok else f"AMOUNT MISMATCH -- Difference: RM {diff:.2f}"

    _rrect(draw, [PAD, y, W-PAD, y+52], 8, m_fill, m_bd, 2)
    draw.text((PAD+12, y+8),  "Amount Comparison", font=F["bold"], fill=m_col)
    draw.text((PAD+12, y+28), f"Voucher: RM {v_amt:.2f}   |   Receipt: RM {r_amt:.2f}   |   {m_label}",
              font=F["body"], fill=m_col)
    y += 64

    # ── CV Pipeline summary ───────────────────────────────────────────────────
    cv_max_w = W - (PAD+12)*2
    steps = voucher_data.get("cv_processing", {}).get("preprocessing", [
        "Grayscale conversion","Resize to standard width",
        "CLAHE contrast enhancement","Adaptive thresholding","Denoising (fastNlMeans)"
    ])
    prep_lines = _wrap_text(draw, "Preprocessing:  " + "  ->  ".join(steps), F["mono"], cv_max_w)
    info_lines = _wrap_text(draw,
        "OCR: Tesseract  |  Feature Extraction: Regex + Keyword rules  |  Output: Annotated image + Report card",
        F["mono"], cv_max_w)

    cv_line_h = 18
    cv_box_h  = 38 + (len(prep_lines) + len(info_lines)) * cv_line_h + 8
    _rrect(draw, [PAD, y, W-PAD, y+cv_box_h], 8, C["light"], C["gray"], 1)
    _section_header(draw, PAD+12, y+8, W-PAD*2-24, "CV Pipeline Summary", F)
    ly = y + 38
    for line in prep_lines + info_lines:
        draw.text((PAD+12, ly), line, font=F["mono"], fill=C["text"])
        ly += cv_line_h
    y += cv_box_h + 12

    # ── Issues / next steps ───────────────────────────────────────────────────
    issue_max_w = W - PAD*2 - 24
    line_h = 22

    if blocking_issues:
        lines, indent_px = _numbered_lines(draw, blocking_issues, F["body"], issue_max_w)
        box_h = 32 + len(lines) * line_h + 8
        _rrect(draw, [PAD, y, W-PAD, y+box_h], 8, C["red_bg"], C["red_bd"], 2)
        draw.text((PAD+12, y+8), "Issues to Fix Before Submitting", font=F["header"], fill=C["red"])
        iy = y + 32
        for idx, line, is_first in lines:
            if is_first:
                draw.text((PAD+12, iy), f"{idx}.  {line}", font=F["body"], fill=C["red"])
            else:
                draw.text((PAD+12+indent_px, iy), line, font=F["body"], fill=C["red"])
            iy += line_h
        y += box_h + 10

    if next_steps:
        lines, indent_px = _numbered_lines(draw, next_steps, F["body"], issue_max_w)
        box_h = 32 + len(lines) * line_h + 8
        _rrect(draw, [PAD, y, W-PAD, y+box_h], 8, C["green_bg"], C["green_bd"], 2)
        draw.text((PAD+12, y+8), "What to Do Next", font=F["header"], fill=C["green"])
        ny = y + 32
        for idx, line, is_first in lines:
            if is_first:
                draw.text((PAD+12, ny), f"{idx}.  {line}", font=F["body"], fill=C["green"])
            else:
                draw.text((PAD+12+indent_px, ny), line, font=F["body"], fill=C["green"])
            ny += line_h
        y += box_h + 10

    # ── Footer ────────────────────────────────────────────────────────────────
    footer_y = y + 14
    final_h  = footer_y + 36
    img = img.crop((0, 0, W, final_h))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, footer_y, W, final_h], fill=C["dark"])
    draw.text((PAD, footer_y+10),
              "For human review only. This report does not approve or reject any claim.",
              font=F["small"], fill=(180, 215, 230))
    rtext = "PettyCash Check -- WID3013"
    rw = F["small"].getlength(rtext)
    draw.text((W - rw - PAD, footer_y+10), rtext, font=F["small"], fill=(180, 215, 230))

    buf = io.BytesIO()
    img.save(buf, format="PNG", dpi=(150, 150))
    buf.seek(0)
    return buf.read()


if __name__ == "__main__":
    dummy_v = {
        "extracted_fields": {
            "date": "19/05/2026", "amount_myr": 33.92, "amount_display": "RM 33.92",
            "description": "Purchase of stationery for event registration booth",
            "category": "Stationery", "confidence": "High",
        },
        "field_confidence": {"date":"high","amount_myr":"high"},
        "missing_fields": [],
        "cv_processing": {
            "blur_score": 2435.9, "brightness": 200.0, "quality_label": "Good",
            "quality_warnings": [],
            "preprocessing": ["Grayscale conversion","Resize to standard width",
                              "CLAHE contrast enhancement","Adaptive thresholding",
                              "Denoising (fastNlMeans)"],
            "ocr_engine": "tesseract",
        },
        "status": "Ready to Submit",
    }
    dummy_r = {
        "extracted_fields": {
            "merchant": "KEDAI ALAT TULIS MAJU", "date": "19/05/2026",
            "amount_myr": 33.92, "amount_display": "RM 33.92",
            "tax_display": "RM 1.92", "payment_method": "Cash",
            "category": "Stationery", "confidence": "High",
        },
        "field_confidence": {"date":"high","amount_myr":"high","merchant":"high"},
        "missing_fields": [],
        "cv_processing": {
            "blur_score": 1800.0, "brightness": 210.0, "quality_label": "Good",
            "quality_warnings": [],
            "preprocessing": ["Grayscale conversion","Resize to standard width",
                              "CLAHE contrast enhancement","Adaptive thresholding",
                              "Denoising (fastNlMeans)"],
            "ocr_engine": "tesseract",
        },
        "status": "Ready to Submit",
    }
    card = generate_report_card(
        dummy_v, dummy_r, "Ready to Submit", [],
        ["Attach receipt to voucher","Submit to treasurer","Use /export for CSV"]
    )
    with open("/mnt/user-data/outputs/report_card_clean.png","wb") as f:
        f.write(card)
    print(f"Generated {len(card)} bytes")

    # Test needs review
    dummy_v2 = dict(dummy_v)
    dummy_v2["missing_fields"] = ["signature"]
    dummy_v2["extracted_fields"] = dict(dummy_v["extracted_fields"])
    dummy_v2["extracted_fields"]["description"] = (
        "Purchase of stationery and office supplies for the upcoming event registration booth setup"
    )
    dummy_r2 = dict(dummy_r)
    dummy_r2["extracted_fields"] = dict(dummy_r["extracted_fields"])
    dummy_r2["extracted_fields"]["amount_myr"] = 45.00
    dummy_r2["extracted_fields"]["amount_display"] = "RM 45.00"
    dummy_r2["extracted_fields"]["merchant"] = "KEDAI ALAT TULIS DAN PERALATAN PEJABAT MAJU SDN BHD"
    dummy_r2["cv_processing"] = dict(dummy_r["cv_processing"])
    dummy_r2["cv_processing"]["quality_label"] = "Needs review"
    dummy_r2["cv_processing"]["blur_score"] = 55.0

    card2 = generate_report_card(
        dummy_v2, dummy_r2, "Needs Review",
        ["Amount mismatch -- voucher RM 33.92 vs receipt RM 45.00",
         "Voucher signature missing -- get it signed before submitting",
         "Receipt missing: receipt number, tax breakdown, and payment reference for full reconciliation",
         "Receipt image quality poor -- retake photo"],
        []
    )
    with open("/mnt/user-data/outputs/report_card_needs_review.png","wb") as f:
        f.write(card2)
    print(f"Generated needs-review card {len(card2)} bytes")
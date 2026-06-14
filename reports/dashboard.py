from __future__ import annotations

from collections import Counter
import base64
from datetime import datetime
from html import escape
from pathlib import Path

from extraction.schema import DashboardInsights, ProcessedReceipt
from reports.charts import category_totals, generate_trend_chart


def generate_dashboard_html(
    receipts: list[ProcessedReceipt],
    output_path: str | Path,
    starting_float: float | None = None,
    ai_insights: DashboardInsights | None = None,
) -> str:
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    html = build_dashboard_html(
        receipts,
        output_path=output_path,
        starting_float=starting_float,
        ai_insights=ai_insights,
    )
    Path(output_path).write_text(html, encoding="utf-8")
    return str(output_path)


def build_dashboard_html(
    receipts: list[ProcessedReceipt],
    output_path: str | Path,
    starting_float: float | None = None,
    ai_insights: DashboardInsights | None = None,
) -> str:
    total_receipts = len(receipts)
    total_amount = sum(receipt.claim.amount_myr or 0 for receipt in receipts)
    float_status_html = build_float_status_html(starting_float, total_amount)
    known_amounts = [receipt.claim.amount_myr for receipt in receipts if receipt.claim.amount_myr is not None]
    average_amount = total_amount / len(known_amounts) if known_amounts else 0
    totals = category_totals(receipts)
    top_category = next(iter(totals.keys()), "Needs review")
    needs_review_count = sum(1 for receipt in receipts if needs_human_review(receipt))
    high_confidence_count = sum(1 for receipt in receipts if receipt.claim.confidence == "High")
    warning_count = sum(len(receipt.quality.warnings) for receipt in receipts)
    missing_counter = Counter(field for receipt in receipts for field in receipt.claim.missing_fields)
    unknown_category_count = sum(1 for receipt in receipts if category_needs_review(receipt))

    insights = build_insights(receipts, totals, missing_counter, needs_review_count, unknown_category_count)
    ai_html = build_ai_insights_html(ai_insights)
    rows = "\n".join(build_receipt_row(index, receipt) for index, receipt in enumerate(receipts, start=1))
    guidance_cards = build_receipt_guidance_cards(receipts)
    missing_html = build_missing_fields_html(missing_counter)
    trend_chart_path = generate_trend_chart(
        [receipt.claim for receipt in receipts],
        Path(output_path).parent / "spending_trend.png",
    )
    trend_chart_html = chart_image_html(
        trend_chart_path,
        "Daily spending trend",
        "No dated receipt totals were detected yet.",
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Petty Cash Claim Dashboard</title>
  <style>
    :root {{
      --ink: #18212f;
      --muted: #667085;
      --line: #d9e2ec;
      --paper: #f7f9fb;
      --panel: #ffffff;
      --blue: #2477a6;
      --green: #268b68;
      --amber: #b7791f;
      --red: #b42318;
      --purple: #6658b8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--paper);
      color: var(--ink);
      font-family: Arial, Helvetica, sans-serif;
      line-height: 1.45;
    }}
    header {{
      background: #10243a;
      color: white;
      padding: 28px 32px;
      border-bottom: 6px solid #2aa876;
    }}
    header h1 {{ margin: 0 0 8px; font-size: 30px; letter-spacing: 0; }}
    header p {{ margin: 0; color: #d7e7f4; max-width: 920px; }}
    main {{ max-width: 1180px; margin: 0 auto; padding: 26px; }}
    .grid {{ display: grid; gap: 16px; }}
    .kpis {{ grid-template-columns: repeat(5, minmax(0, 1fr)); }}
    .two {{ grid-template-columns: minmax(0, 1.25fr) minmax(320px, .75fr); align-items: start; }}
    .three {{ grid-template-columns: repeat(3, minmax(0, 1fr)); align-items: start; }}
    .panel {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
      box-shadow: 0 1px 2px rgba(16, 36, 58, .06);
    }}
    .kpi .label {{ color: var(--muted); font-size: 13px; margin-bottom: 8px; }}
    .kpi .value {{ font-size: 25px; font-weight: 700; }}
    .kpi .hint {{ color: var(--muted); font-size: 12px; margin-top: 6px; }}
    h2 {{ margin: 0 0 14px; font-size: 19px; }}
    h3 {{ margin: 0 0 8px; font-size: 15px; }}
    .insights {{ display: grid; gap: 10px; }}
    .insight {{
      border-left: 4px solid var(--blue);
      background: #f4f9fc;
      padding: 11px 12px;
      border-radius: 6px;
    }}
    .insight.warn {{ border-left-color: var(--amber); background: #fff8eb; }}
    .insight.bad {{ border-left-color: var(--red); background: #fff2f0; }}
    .chart svg {{ width: 100%; height: auto; display: block; }}
    .chart-image {{ width: 100%; height: auto; display: block; border-radius: 8px; border: 1px solid var(--line); background: #fff; }}
    .review-meter {{
      display: grid;
      grid-template-columns: 132px 1fr;
      gap: 16px;
      align-items: center;
    }}
    .donut {{
      width: 132px;
      height: 132px;
      border-radius: 50%;
      background: conic-gradient(var(--amber) 0 {review_percent(needs_review_count, total_receipts)}%, var(--green) 0 100%);
      display: grid;
      place-items: center;
    }}
    .donut span {{
      width: 82px;
      height: 82px;
      border-radius: 50%;
      background: white;
      display: grid;
      place-items: center;
      font-weight: 700;
      font-size: 21px;
    }}
    .legend {{ display: grid; gap: 8px; color: var(--muted); }}
    .dot {{ display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 7px; }}
    .green {{ background: var(--green); }}
    .amber {{ background: var(--amber); }}
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; min-width: 1080px; }}
    th, td {{ border-bottom: 1px solid var(--line); padding: 10px 8px; text-align: left; vertical-align: top; }}
    th {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; background: #f8fafc; }}
    td {{ font-size: 13px; }}
    .pill {{
      display: inline-block;
      padding: 3px 8px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 700;
      background: #eef6ff;
      color: var(--blue);
      white-space: nowrap;
    }}
    .pill.good {{ background: #eaf7f0; color: var(--green); }}
    .pill.warn {{ background: #fff1d6; color: var(--amber); }}
    .pill.bad {{ background: #ffe5e1; color: var(--red); }}
    .muted {{ color: var(--muted); }}
    .ai-box {{
      background: #f7f5ff;
      border: 1px solid #ddd6fe;
      border-left: 4px solid var(--purple);
      border-radius: 8px;
      padding: 14px;
      margin-top: 10px;
    }}
    .ai-box p {{ margin: 0 0 10px; }}
    .ai-box ul {{ margin: 8px 0 0 20px; padding: 0; }}
    .cards {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 12px;
    }}
    .receipt-card {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 13px;
      background: #fbfdff;
    }}
    .receipt-image-strip {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
      margin: 10px 0 12px;
    }}
    .receipt-image-frame {{
      border: 1px solid var(--line);
      border-radius: 8px;
      overflow: hidden;
      background: white;
    }}
    .receipt-image-label {{
      padding: 6px 8px;
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: .04em;
      color: var(--muted);
      border-bottom: 1px solid var(--line);
      background: #f8fafc;
    }}
    .receipt-image {{
      display: block;
      width: 100%;
      height: 180px;
      object-fit: contain;
      background: #f8fafc;
    }}
    .receipt-image-placeholder {{
      display: grid;
      place-items: center;
      min-height: 180px;
      color: var(--muted);
      background: #f8fafc;
      font-size: 13px;
    }}
    .receipt-card ul {{ margin: 8px 0 0 18px; padding: 0; }}
    .footer {{ color: var(--muted); font-size: 12px; margin-top: 18px; }}
    @media (max-width: 900px) {{
      .kpis, .two, .three {{ grid-template-columns: 1fr; }}
      .receipt-image-strip {{ grid-template-columns: 1fr; }}
      main {{ padding: 16px; }}
      header {{ padding: 22px 18px; }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>Petty Cash Claim Dashboard</h1>
    <p>Readable session report for accounting students and petty cash custodians. This dashboard prepares claim information for human review; it does not approve or reject claims.</p>
  </header>
  <main>
    {float_status_html}

    <section class="grid kpis">
      {kpi("Receipts", str(total_receipts), "Images processed")}
      {kpi("Claimed total", money(total_amount), "Detected RM amounts")}
      {kpi("Average receipt", money(average_amount), "Based on detected totals")}
      {kpi("Top category", escape(top_category), "Largest category by amount")}
      {kpi("Need review", str(needs_review_count), "Receipts with missing or uncertain data")}
    </section>

    <section class="grid three" style="margin-top:16px">
      <div class="panel">
        <h2>Category Spending Diagram</h2>
        <div class="chart">{category_bar_svg(totals)}</div>
      </div>
      <div class="panel">
        <h2>Daily Spending Trend</h2>
        {trend_chart_html}
      </div>
      <div class="panel">
        <h2>Review Status</h2>
        <div class="review-meter">
          <div class="donut"><span>{review_percent(needs_review_count, total_receipts):.0f}%</span></div>
          <div class="legend">
            <div><span class="dot amber"></span>{needs_review_count} receipt(s) need human review</div>
            <div><span class="dot green"></span>{max(total_receipts - needs_review_count, 0)} receipt(s) look complete</div>
            <div class="muted">{high_confidence_count} high-confidence extraction(s), {warning_count} image quality warning(s)</div>
          </div>
        </div>
      </div>
    </section>

    <section class="grid two" style="margin-top:16px">
      <div class="panel">
        <h2>AI Learning Insights</h2>
        {ai_html}
      </div>
      <div class="panel">
        <h2>Computed Checks</h2>
        <div class="insights">{insights}</div>
      </div>
    </section>

    <section class="grid two" style="margin-top:16px">
      <div class="panel">
        <h2>Missing Field Checklist</h2>
        {missing_html}
      </div>
      <div class="panel">
        <h2>How To Use This Dashboard</h2>
        <div class="insights">
          {insight("Use this dashboard to prepare and review claim data, not to approve claims automatically.")}
          {insight("If a category says Miscellaneous or needs review, check the receipt item lines and write the correct purpose manually.", "warn")}
          {insight("Keep the original receipt image or paper receipt as supporting evidence.")}
        </div>
      </div>
    </section>

    <section class="panel" style="margin-top:16px">
      <h2>Per-Receipt AI Guidance</h2>
      <div class="cards">{guidance_cards}</div>
    </section>

    <section class="panel" style="margin-top:16px">
      <h2>Receipt Details</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Date</th>
              <th>Merchant/Payee</th>
              <th>Category</th>
              <th>Amount</th>
              <th>Tax/SST</th>
              <th>Confidence</th>
              <th>Quality</th>
              <th>Needs Attention</th>
              <th>AI Purpose / Reason</th>
            </tr>
          </thead>
          <tbody>{rows or empty_row()}</tbody>
        </table>
      </div>
    </section>

    <p class="footer">Generated {escape(datetime.now().strftime("%Y-%m-%d %H:%M"))}. Keep original receipts and review uncertain fields before submitting any petty cash claim.</p>
  </main>
</body>
</html>"""


def kpi(label: str, value: str, hint: str) -> str:
    return f"""<div class="panel kpi">
  <div class="label">{escape(label)}</div>
  <div class="value">{value}</div>
  <div class="hint">{escape(hint)}</div>
</div>"""


def money(value: float) -> str:
    return f"RM {value:,.2f}"


def build_float_status_html(starting_float: float | None, total_claimed_amount: float) -> str:
    if starting_float is None:
        return (
            '<section class="panel" style="margin-top:16px">'
            '<h2>Petty Cash Float Status</h2>'
            '<p class="muted">Set starting float with /float &lt;amount&gt;</p>'
            '</section>'
        )

    remaining_balance = starting_float - total_claimed_amount
    threshold = starting_float * 0.2
    warning_banner = (
        '<div class="insight warn">Top-up recommended</div>' if remaining_balance < threshold else ""
    )
    return f"""<section class="panel" style="margin-top:16px">
  <h2>Petty Cash Float Status</h2>
  {warning_banner}
  <div class="grid three" style="margin-top:12px">
    {kpi("Starting Float", money(starting_float), "Amount set with /float")}
    {kpi("Total Claimed", money(total_claimed_amount), "Current receipts in session")}
    {kpi("Remaining Balance", money(remaining_balance), "Starting float minus total claimed")}
  </div>
</section>"""


def needs_human_review(receipt: ProcessedReceipt) -> bool:
    return bool(receipt.claim.missing_fields) or receipt.claim.confidence != "High" or category_needs_review(receipt)


def category_needs_review(receipt: ProcessedReceipt) -> bool:
    claim = receipt.claim
    if claim.category == "Miscellaneous":
        return True
    return any("No category keyword matched" in note for note in claim.notes)


def review_percent(needs_review_count: int, total_receipts: int) -> float:
    if total_receipts <= 0:
        return 0
    return round((needs_review_count / total_receipts) * 100, 1)


def category_bar_svg(totals: dict[str, float]) -> str:
    if not totals:
        return '<p class="muted">No category amounts were detected yet.</p>'

    width = 860
    row_height = 54
    left = 220
    right = 90
    chart_width = width - left - right
    height = max(120, 32 + row_height * len(totals))
    max_value = max(totals.values()) or 1
    colors = ["#2477a6", "#268b68", "#b7791f", "#6658b8", "#c45a35", "#3d6f6d", "#8d5a97"]
    rows = []
    for index, (category, value) in enumerate(totals.items()):
        y = 28 + index * row_height
        bar_width = max(8, (value / max_value) * chart_width)
        color = colors[index % len(colors)]
        rows.append(
            f'<text x="0" y="{y + 20}" font-size="14" fill="#18212f">{escape(category)}</text>'
            f'<rect x="{left}" y="{y}" width="{bar_width:.1f}" height="28" rx="5" fill="{color}"></rect>'
            f'<text x="{left + bar_width + 10:.1f}" y="{y + 20}" font-size="13" fill="#667085">{money(value)}</text>'
        )
    return f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Category spending bar chart">{"".join(rows)}</svg>'


def chart_image_html(chart_path: str | None, title: str, fallback_text: str) -> str:
    src = image_data_uri(chart_path)
    if src is None:
        return f'<p class="muted">{escape(fallback_text)}</p>'
    return f'<img class="chart-image" src="{src}" alt="{escape(title)}" />'


def build_insights(
    receipts: list[ProcessedReceipt],
    totals: dict[str, float],
    missing_counter: Counter[str],
    needs_review_count: int,
    unknown_category_count: int,
) -> str:
    if not receipts:
        return insight("Upload receipt images first, then run /dashboard to generate insights.", "warn")

    items: list[str] = []
    total_amount = sum(receipt.claim.amount_myr or 0 for receipt in receipts)
    if totals:
        top_category, top_amount = next(iter(totals.items()))
        share = (top_amount / total_amount * 100) if total_amount else 0
        items.append(insight(f"Most spending is in {top_category}: {money(top_amount)} ({share:.0f}% of detected spending)."))
    else:
        items.append(insight("No reliable total amounts were detected yet, so spending cannot be summarized.", "bad"))

    if unknown_category_count:
        items.append(
            insight(
                f"{unknown_category_count} receipt(s) have category marked for review. This usually means the receipt does not show item names like pen, printing, parking, food, or banner.",
                "warn",
            )
        )

    if missing_counter:
        field, count = missing_counter.most_common(1)[0]
        items.append(insight(f"The most common missing field is {field} on {count} receipt(s). Ask users to photograph the full receipt header and total area.", "warn"))
    else:
        items.append(insight("All required claim fields were found for the current receipts. Still compare against original receipts before submission."))

    if needs_review_count:
        items.append(insight(f"{needs_review_count} receipt(s) should be checked manually before export or submission.", "warn"))
    else:
        items.append(insight("No receipt is currently flagged for manual review by the prototype."))

    quality_warning_count = sum(len(receipt.quality.warnings) for receipt in receipts)
    if quality_warning_count:
        items.append(insight(f"There are {quality_warning_count} image quality warning(s). Retake blurry, low-light, cropped, or low-contrast receipts.", "warn"))

    return "\n".join(items)


def build_ai_insights_html(ai_insights: DashboardInsights | None) -> str:
    if ai_insights is None:
        return '<p class="muted">AI insight generation was not run for this dashboard.</p>'

    parts = ['<div class="ai-box">']
    if ai_insights.batch_summary:
        parts.append(f"<p><strong>Batch summary:</strong> {escape(ai_insights.batch_summary)}</p>")
    if ai_insights.student_learning_note:
        parts.append(f"<p><strong>Accounting note:</strong> {escape(ai_insights.student_learning_note)}</p>")
    parts.append(f'<p class="muted">Insight source: {escape(ai_insights.source)}</p>')
    parts.append("</div>")

    if ai_insights.spending_observations:
        parts.append("<h3>Spending observations</h3>")
        parts.append("<ul>" + "".join(f"<li>{escape(item)}</li>" for item in ai_insights.spending_observations) + "</ul>")
    if ai_insights.review_warnings:
        parts.append("<h3>Review warnings</h3>")
        parts.append("<ul>" + "".join(f"<li>{escape(item)}</li>" for item in ai_insights.review_warnings) + "</ul>")
    if ai_insights.action_items:
        parts.append("<h3>Recommended next steps</h3>")
        parts.append("<ul>" + "".join(f"<li>{escape(item)}</li>" for item in ai_insights.action_items) + "</ul>")
    return "\n".join(parts)


def build_receipt_guidance_cards(receipts: list[ProcessedReceipt]) -> str:
    if not receipts:
        return '<p class="muted">No receipt guidance yet.</p>'

    cards: list[str] = []
    for index, receipt in enumerate(receipts, start=1):
        claim = receipt.claim
        checklist = claim.ai_review_checklist or ["Compare this row with the original receipt before submission."]
        flags = claim.ai_risk_flags or ["No extra AI warning for this receipt."]
        image_strip = build_image_strip(receipt)
        cards.append(
            f"""<div class="receipt-card">
  <h3>Receipt {index}: {escape(claim.merchant)}</h3>
  {image_strip}
  <p><strong>Purpose:</strong> {escape(claim.ai_suggested_purpose or claim.description)}</p>
  <p><strong>Category reason:</strong> {escape(claim.ai_category_reason)}</p>
  <p><strong>Student note:</strong> {escape(claim.ai_student_explanation)}</p>
  <p><strong>Checklist:</strong></p>
  <ul>{"".join(f"<li>{escape(item)}</li>" for item in checklist[:5])}</ul>
  <p><strong>Review flags:</strong></p>
  <ul>{"".join(f"<li>{escape(item)}</li>" for item in flags[:4])}</ul>
</div>"""
        )
    return "\n".join(cards)


def build_image_strip(receipt: ProcessedReceipt) -> str:
    images = [
        ("Original", receipt.original_image_path),
        ("Preprocessed for OCR", receipt.preprocessed_image_path),
        ("OCR regions", receipt.annotated_image_path),
    ]
    frames: list[str] = []
    for caption, path in images:
        src = image_data_uri(path)
        if src is None:
            frames.append(
                f'''<div class="receipt-image-frame">
  <div class="receipt-image-label">{escape(caption)}</div>
  <div class="receipt-image-placeholder">Image unavailable</div>
</div>'''
            )
            continue
        frames.append(
            f'''<div class="receipt-image-frame">
  <div class="receipt-image-label">{escape(caption)}</div>
  <img src="{src}" alt="{escape(caption)}" class="receipt-image" />
</div>'''
        )
    return f'<div class="receipt-image-strip">{"".join(frames)}</div>'


def image_data_uri(path: str | Path | None) -> str | None:
    if not path:
        return None
    image_path = Path(path)
    if not image_path.exists():
        return None
    suffix = image_path.suffix.lower()
    mime_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(suffix, "image/png")
    data = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{data}"


def insight(text: str, level: str = "good") -> str:
    css = "insight"
    if level == "warn":
        css += " warn"
    elif level == "bad":
        css += " bad"
    return f'<div class="{css}">{escape(text)}</div>'


def build_missing_fields_html(missing_counter: Counter[str]) -> str:
    if not missing_counter:
        return '<p class="muted">No missing required fields detected.</p>'
    items = "\n".join(f"<li>{escape(field)} <strong>{count}</strong></li>" for field, count in missing_counter.most_common())
    return f"<ul>{items}</ul>"


def build_receipt_row(index: int, receipt: ProcessedReceipt) -> str:
    claim = receipt.claim
    missing = ", ".join(claim.missing_fields)
    if category_needs_review(receipt):
        missing = f"{missing}, category" if missing else "category"
    missing = missing or "None"
    return f"""<tr>
  <td>{index}</td>
  <td>{escape(claim.date)}</td>
  <td>{escape(claim.merchant)}</td>
  <td>{escape(claim.category)}</td>
  <td>{escape(claim.amount_display())}</td>
  <td>{escape(claim.tax_display())}</td>
  <td>{confidence_pill(claim.confidence)}</td>
  <td>{quality_pill(receipt.quality.label)}</td>
  <td>{escape(missing)}</td>
  <td>{escape(claim.ai_suggested_purpose or claim.description)}<br><span class="muted">{escape(claim.ai_category_reason)}</span></td>
</tr>"""


def confidence_pill(confidence: str) -> str:
    css = "pill good" if confidence == "High" else "pill warn" if confidence == "Medium" else "pill bad"
    return f'<span class="{css}">{escape(confidence)}</span>'


def quality_pill(label: str) -> str:
    css = "pill good" if label == "Good" else "pill warn" if label == "Needs review" else "pill bad"
    return f'<span class="{css}">{escape(label)}</span>'


def empty_row() -> str:
    return '<tr><td colspan="10" class="muted">No receipts processed yet.</td></tr>'

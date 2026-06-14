from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt

from extraction.schema import ProcessedReceipt, ReceiptClaim


def category_totals(receipts: list[ProcessedReceipt]) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for receipt in receipts:
        if receipt.claim.amount_myr is not None:
            totals[receipt.claim.category] += receipt.claim.amount_myr
    return dict(sorted(totals.items(), key=lambda item: item[1], reverse=True))


def generate_spending_chart(receipts: list[ProcessedReceipt], output_path: str | Path) -> str | None:
    totals = category_totals(receipts)
    if not totals:
        return None

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    categories = list(totals.keys())
    values = list(totals.values())

    plt.figure(figsize=(8, 4.8))
    bars = plt.bar(categories, values, color="#2D7D9A")
    plt.title("Petty Cash Spending by Category")
    plt.ylabel("Amount (RM)")
    plt.xticks(rotation=25, ha="right")
    plt.grid(axis="y", linestyle="--", alpha=0.35)

    for bar, value in zip(bars, values):
        plt.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), f"RM {value:.2f}", ha="center", va="bottom")

    plt.tight_layout()
    plt.savefig(output_path, dpi=160)
    plt.close()
    return str(output_path)


def generate_trend_chart(claims: list[ReceiptClaim], output_path: str | Path) -> str | None:
    daily_totals: dict[datetime.date, float] = defaultdict(float)
    for claim in claims:
        if claim.amount_myr is None or claim.date == "Needs review":
            continue
        parsed_date = parse_claim_date(claim.date)
        if parsed_date is None:
            continue
        daily_totals[parsed_date] += claim.amount_myr

    if not daily_totals:
        return None

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    ordered_dates = sorted(daily_totals)
    values = [daily_totals[day] for day in ordered_dates]
    labels = [day.strftime("%d/%m") for day in ordered_dates]
    x_positions = list(range(len(labels)))

    plt.figure(figsize=(8, 4.8))
    plt.bar(x_positions, values, color="#268b68", alpha=0.55, label="Daily spending")
    plt.plot(x_positions, values, color="#2477a6", marker="o", linewidth=2.2, label="Trend")
    plt.title("Petty Cash Spending Trend by Date")
    plt.ylabel("Amount (RM)")
    plt.xlabel("Date")
    plt.grid(axis="y", linestyle="--", alpha=0.35)
    plt.xticks(x_positions, labels, rotation=25, ha="right")
    plt.legend(frameon=False)

    for x_position, value in zip(x_positions, values):
        plt.text(x_position, value, f"RM {value:.2f}", ha="center", va="bottom", fontsize=9)

    plt.tight_layout()
    plt.savefig(output_path, dpi=160)
    plt.close()
    return str(output_path)


def parse_claim_date(date_text: str) -> datetime.date | None:
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(date_text, fmt).date()
        except ValueError:
            continue
    return None


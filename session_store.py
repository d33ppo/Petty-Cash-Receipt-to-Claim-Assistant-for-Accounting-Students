from __future__ import annotations

from collections import Counter
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from extraction.schema import ProcessedReceipt


@dataclass
class UserSession:
    chat_id: int
    root_dir: Path
    receipts: list[ProcessedReceipt] = field(default_factory=list)
    starting_float: float | None = None
    receipt_message_ids: dict[int, int] = field(default_factory=dict)
    voucher_amounts: dict[int, float] = field(default_factory=dict)
    expecting_voucher: bool = False

    @property
    def image_dir(self) -> Path:
        return self.root_dir / "images"

    @property
    def output_dir(self) -> Path:
        return self.root_dir / "outputs"

    def ensure_dirs(self) -> None:
        self.image_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)


class SessionStore:
    def __init__(self, temp_dir: Path) -> None:
        self.temp_dir = temp_dir
        self.sessions: dict[int, UserSession] = {}

    def get(self, chat_id: int) -> UserSession:
        if chat_id not in self.sessions:
            session = UserSession(chat_id=chat_id, root_dir=self.temp_dir / "sessions" / str(chat_id))
            session.ensure_dirs()
            self.sessions[chat_id] = session
        return self.sessions[chat_id]

    def add_receipt(self, chat_id: int, receipt: ProcessedReceipt) -> None:
        self.get(chat_id).receipts.append(receipt)

    def set_starting_float(self, chat_id: int, amount: float) -> None:
        self.get(chat_id).starting_float = amount

    def link_receipt_message(self, chat_id: int, message_id: int, receipt_index: int) -> None:
        self.get(chat_id).receipt_message_ids[message_id] = receipt_index

    def get_receipt_by_message(self, chat_id: int, message_id: int) -> ProcessedReceipt | None:
        session = self.get(chat_id)
        receipt_index = session.receipt_message_ids.get(message_id)
        if receipt_index is None:
            return None
        if receipt_index < 0 or receipt_index >= len(session.receipts):
            return None
        return session.receipts[receipt_index]

    def set_voucher_amount(self, chat_id: int, message_id: int, amount: float) -> None:
        self.get(chat_id).voucher_amounts[message_id] = amount

    def reset(self, chat_id: int, retain_files: bool = False) -> None:
        session = self.sessions.pop(chat_id, None)
        session_path = self.temp_dir / "sessions" / str(chat_id)
        if not retain_files and session_path.exists():
            shutil.rmtree(session_path, ignore_errors=True)
        if session is not None and retain_files:
            session.receipts.clear()

    def get_insights(self, chat_id: int) -> dict:
        receipts = self.get(chat_id).receipts
        category_counts = Counter(receipt.claim.category for receipt in receipts)
        date_counts = Counter(receipt.claim.date for receipt in receipts)
        duplicate_dates = [date for date, count in date_counts.items() if count > 1]
        missing_field_count = sum(1 for receipt in receipts if receipt.claim.missing_fields)
        top_category = category_counts.most_common(1)[0][0] if category_counts else "None"

        return {
            "category_counts": category_counts,
            "duplicate_dates": duplicate_dates,
            "missing_field_count": missing_field_count,
            "top_category": top_category,
        }


from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from extraction.schema import ProcessedReceipt


@dataclass
class UserSession:
    chat_id: int
    root_dir: Path
    receipts: list[ProcessedReceipt] = field(default_factory=list)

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

    def reset(self, chat_id: int, retain_files: bool = False) -> None:
        session = self.sessions.pop(chat_id, None)
        session_path = self.temp_dir / "sessions" / str(chat_id)
        if not retain_files and session_path.exists():
            shutil.rmtree(session_path, ignore_errors=True)
        if session is not None and retain_files:
            session.receipts.clear()


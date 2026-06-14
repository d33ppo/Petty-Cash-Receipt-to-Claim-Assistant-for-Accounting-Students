from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    ocr_engine: str
    tesseract_cmd: str
    llm_provider: str
    ilmu_api_key: str
    ilmu_base_url: str
    ilmu_chat_completions_url: str
    ilmu_model: str
    openai_compatible_api_key: str
    openai_compatible_base_url: str
    openai_compatible_model: str
    temp_dir: Path
    retain_receipts: bool
    signature_check_enabled: bool


def load_settings() -> Settings:
    load_dotenv()
    temp_dir = Path(os.getenv("TEMP_DIR", "temp"))
    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        ocr_engine=os.getenv("OCR_ENGINE", "tesseract").strip().lower(),
        tesseract_cmd=os.getenv("TESSERACT_CMD", "").strip(),
        llm_provider=os.getenv("LLM_PROVIDER", "mock").strip().lower(),
        ilmu_api_key=os.getenv("ILMU_API_KEY", ""),
        ilmu_base_url=os.getenv("ILMU_BASE_URL", ""),
        ilmu_chat_completions_url=os.getenv("ILMU_CHAT_COMPLETIONS_URL", ""),
        ilmu_model=os.getenv("ILMU_MODEL", ""),
        openai_compatible_api_key=os.getenv("OPENAI_COMPATIBLE_API_KEY", ""),
        openai_compatible_base_url=os.getenv("OPENAI_COMPATIBLE_BASE_URL", ""),
        openai_compatible_model=os.getenv("OPENAI_COMPATIBLE_MODEL", ""),
        temp_dir=temp_dir,
        retain_receipts=os.getenv("RETAIN_RECEIPTS", "false").strip().lower() in {"1", "true", "yes"},
        signature_check_enabled=os.getenv("SIGNATURE_CHECK_ENABLED", "false").strip().lower() in {"1", "true", "yes"},
    )

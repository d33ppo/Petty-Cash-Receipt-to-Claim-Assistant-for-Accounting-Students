from __future__ import annotations

from datetime import datetime
from typing import Optional, Any

from pydantic import BaseModel, Field


class OCRBox(BaseModel):
    text: str
    confidence: float
    left: int
    top: int
    width: int
    height: int


class QualityReport(BaseModel):
    label: str
    blur_score: float
    brightness: float
    contrast: float
    warnings: list[str] = Field(default_factory=list)


class ReceiptClaim(BaseModel):
    merchant: str = "Needs review"
    receipt_no: str = "Needs review"
    date: str = "Needs review"
    amount_myr: Optional[float] = None
    tax_myr: Optional[float] = None
    payment_method: str = "Needs review"
    description: str = "Needs review"
    category: str = "Miscellaneous"
    confidence: str = "Low"
    field_confidence: dict[str, str] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    ai_category_reason: str = ""
    ai_review_checklist: list[str] = Field(default_factory=list)
    ai_student_explanation: str = ""
    ai_suggested_purpose: str = ""
    ai_risk_flags: list[str] = Field(default_factory=list)
    source_file: str = ""
    ocr_text: str = ""

    def readiness_score(self, quality_warnings: list[str]) -> int:
        score = 100
        score -= len(self.missing_fields) * 20
        if self.confidence == "Low":
            score -= 15
        if quality_warnings:
            score -= 10
        return max(0, score)

    def readiness_label(self, score: int) -> str:
        if score >= 80:
            return "Ready to submit"
        if score >= 50:
            return "Needs minor fixes"
        return "Needs review"

    def amount_display(self) -> str:
        return f"RM {self.amount_myr:.2f}" if self.amount_myr is not None else "Needs review"

    def tax_display(self) -> str:
        return f"RM {self.tax_myr:.2f}" if self.tax_myr is not None else "Not visible"

    def csv_row(self) -> dict[str, str | float | None]:
        return {
            "date": self.date,
            "merchant": self.merchant,
            "receipt_no": self.receipt_no,
            "description": self.description,
            "category": self.category,
            "amount_myr": self.amount_myr,
            "tax_myr": self.tax_myr,
            "payment_method": self.payment_method,
            "confidence": self.confidence,
            "missing_fields": "; ".join(self.missing_fields),
            "notes": "; ".join(self.notes),
            "source_file": self.source_file,
        }


class ProcessedReceipt(BaseModel):
    claim: ReceiptClaim
    quality: QualityReport
    original_image_path: Optional[str] = None
    annotated_image_path: Optional[str] = None
    preprocessed_image_path: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat(timespec="seconds") + "Z")
    status: Optional[dict[str, Any]] = None


class DashboardInsights(BaseModel):
    batch_summary: str = ""
    student_learning_note: str = ""
    action_items: list[str] = Field(default_factory=list)
    spending_observations: list[str] = Field(default_factory=list)
    review_warnings: list[str] = Field(default_factory=list)
    source: str = "local"

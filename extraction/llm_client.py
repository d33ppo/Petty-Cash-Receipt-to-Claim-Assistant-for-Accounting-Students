from __future__ import annotations

import json
from typing import Any

import requests

from config import Settings
from extraction.schema import DashboardInsights, ProcessedReceipt, ReceiptClaim


class LLMClient:
    def refine_claim(self, ocr_text: str, claim: ReceiptClaim) -> ReceiptClaim:
        return add_local_claim_guidance(claim)

    def generate_dashboard_insights(self, receipts: list[ProcessedReceipt]) -> DashboardInsights:
        return build_local_dashboard_insights(receipts)


class MockLLMClient(LLMClient):
    pass


class OpenAICompatibleClient(LLMClient):
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        provider_name: str,
        chat_completions_url: str = "",
        append_chat_path: bool = True,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.provider_name = provider_name
        self.chat_completions_url = chat_completions_url.rstrip("/")
        self.append_chat_path = append_chat_path

    def refine_claim(self, ocr_text: str, claim: ReceiptClaim) -> ReceiptClaim:
        if not self.api_key or not (self.base_url or self.chat_completions_url) or not self.model:
            claim.notes.append(f"{self.provider_name} LLM not configured; used rule-based extraction")
            return add_local_claim_guidance(claim)

        endpoint = self.resolve_endpoint()

        prompt = {
            "task": "Clean and classify petty cash receipt fields from OCR text. Do not fabricate missing data.",
            "rules": [
                "Return JSON only.",
                "Use 'Needs review' when uncertain.",
                "Currency is RM/MYR.",
                "Do not approve or reject claims.",
                "Write for Malaysian accounting students in simple language.",
                "You must populate ai_category_reason, ai_review_checklist, ai_student_explanation, ai_suggested_purpose, and ai_risk_flags with meaningful content based on the OCR text. Do not leave them empty or generic.",
            ],
            "required_json_keys": [
                "merchant",
                "receipt_no",
                "date",
                "amount_myr",
                "tax_myr",
                "payment_method",
                "description",
                "category",
                "confidence",
                "missing_fields",
                "notes",
                "ai_category_reason",
                "ai_review_checklist",
                "ai_student_explanation",
                "ai_suggested_purpose",
                "ai_risk_flags",
            ],
            "ocr_text": ocr_text[:6000],
            "current_rule_based_claim": claim.model_dump(),
        }

        try:
            response = requests.post(
                endpoint,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": "You extract petty cash receipt fields for human review."},
                        {"role": "user", "content": json.dumps(prompt)},
                    ],
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                },
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
            content = payload["choices"][0]["message"]["content"]
            refined = json.loads(strip_json_fences(content))
        except Exception as exc:
            claim.notes.append(f"{self.provider_name} LLM unavailable; used rule-based extraction ({exc})")
            return add_local_claim_guidance(claim)

        return add_local_claim_guidance(merge_refined_claim(claim, refined, self.provider_name))

    def generate_dashboard_insights(self, receipts: list[ProcessedReceipt]) -> DashboardInsights:
        fallback = build_local_dashboard_insights(receipts)
        if not self.api_key or not (self.base_url or self.chat_completions_url) or not self.model:
            return fallback

        prompt = {
            "task": "Create a useful petty cash dashboard narrative for non-technical accounting students.",
            "rules": [
                "Return JSON only.",
                "Do not approve or reject claims.",
                "Use simple Malaysian accounting language.",
                "Focus on what humans should review before submitting a petty cash claim.",
                "Do not fabricate missing fields.",
            ],
            "required_json_keys": [
                "batch_summary",
                "student_learning_note",
                "action_items",
                "spending_observations",
                "review_warnings",
            ],
            "receipts": [
                {
                    "merchant": receipt.claim.merchant,
                    "date": receipt.claim.date,
                    "amount_myr": receipt.claim.amount_myr,
                    "tax_myr": receipt.claim.tax_myr,
                    "payment_method": receipt.claim.payment_method,
                    "description": receipt.claim.description,
                    "category": receipt.claim.category,
                    "confidence": receipt.claim.confidence,
                    "missing_fields": receipt.claim.missing_fields,
                    "quality": receipt.quality.label,
                    "quality_warnings": receipt.quality.warnings,
                    "notes": receipt.claim.notes[:5],
                }
                for receipt in receipts
            ],
        }

        try:
            response = requests.post(
                self.resolve_endpoint(),
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": "You explain petty cash receipt batches for human review."},
                        {"role": "user", "content": json.dumps(prompt)},
                    ],
                    "temperature": 0.2,
                },
                timeout=25,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            payload = json.loads(strip_json_fences(content))
        except Exception:
            return fallback

        insights = DashboardInsights(
            batch_summary=str(payload.get("batch_summary") or fallback.batch_summary),
            student_learning_note=str(payload.get("student_learning_note") or fallback.student_learning_note),
            action_items=clean_string_list(payload.get("action_items")) or fallback.action_items,
            spending_observations=clean_string_list(payload.get("spending_observations")) or fallback.spending_observations,
            review_warnings=clean_string_list(payload.get("review_warnings")) or fallback.review_warnings,
            source=self.provider_name,
        )
        return insights

    def resolve_endpoint(self) -> str:
        if self.chat_completions_url:
            return self.chat_completions_url

        endpoint = self.base_url
        if endpoint.endswith("/chat/completions") or endpoint.endswith("/completions"):
            return endpoint
        if self.append_chat_path:
            return f"{endpoint}/chat/completions"
        return endpoint


def strip_json_fences(content: str) -> str:
    content = content.strip()
    if content.startswith("```"):
        content = content.strip("`")
        if content.lower().startswith("json"):
            content = content[4:]
    content = content.strip()
    start = content.find("{")
    end = content.rfind("}")
    if start != -1 and end != -1:
        content = content[start:end + 1]
    return content.strip()


def merge_refined_claim(claim: ReceiptClaim, refined: dict[str, Any], provider_name: str) -> ReceiptClaim:
    allowed_fields = {
        "merchant",
        "receipt_no",
        "date",
        "payment_method",
        "description",
        "category",
        "confidence",
        "ai_category_reason",
        "ai_student_explanation",
        "ai_suggested_purpose",
    }
    for field in allowed_fields:
        value = refined.get(field)
        if isinstance(value, str) and value.strip() and value.strip().lower() != "unknown":
            setattr(claim, field, value.strip())

    for numeric_field in ("amount_myr", "tax_myr"):
        value = refined.get(numeric_field)
        if isinstance(value, (int, float)):
            setattr(claim, numeric_field, float(value))

    missing = refined.get("missing_fields")
    if isinstance(missing, list):
        claim.missing_fields = [str(item) for item in missing if str(item).strip()]

    notes = refined.get("notes")
    if isinstance(notes, list):
        claim.notes.extend(str(item) for item in notes if str(item).strip())

    for list_field in ("ai_review_checklist", "ai_risk_flags"):
        value = refined.get(list_field)
        if isinstance(value, list):
            setattr(claim, list_field, [str(item) for item in value if str(item).strip()])

    claim.notes.append(f"LLM refinement attempted with {provider_name}; human review still required")
    return claim


def clean_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def add_local_claim_guidance(claim: ReceiptClaim) -> ReceiptClaim:
    if not claim.ai_category_reason:
        if claim.category == "Miscellaneous":
            claim.ai_category_reason = "The category needs review because the OCR text did not contain a strong expense keyword."
        else:
            claim.ai_category_reason = f"The category is {claim.category} based on visible receipt keywords and the rule-based mapping."

    if not claim.ai_suggested_purpose:
        if claim.description != "Needs review":
            claim.ai_suggested_purpose = claim.description
        elif claim.category != "Miscellaneous":
            claim.ai_suggested_purpose = f"{claim.category} petty cash expense for student activity or administration."
        else:
            claim.ai_suggested_purpose = "Needs review"

    if not claim.ai_student_explanation:
        claim.ai_student_explanation = (
            "This assistant prepares a claim row from the receipt. A human should compare it with the original receipt "
            "before submitting the petty cash claim."
        )

    if not claim.ai_review_checklist:
        checklist = [
            "Check that the original receipt is attached and readable.",
            "Confirm the date, merchant, and total amount match the receipt.",
            "Confirm the category and purpose are reasonable for the activity.",
        ]
        if claim.tax_myr is None:
            checklist.append("If tax/SST is required, confirm whether it is visible on the receipt.")
        if claim.payment_method == "Needs review":
            checklist.append("Confirm the payment method, especially if the claim should be petty cash.")
        claim.ai_review_checklist = checklist

    if not claim.ai_risk_flags:
        flags = []
        if claim.missing_fields:
            flags.append("Some required claim fields need review.")
        if claim.category == "Miscellaneous":
            flags.append("Category was not confidently identified from item keywords.")
        if claim.amount_myr is None:
            flags.append("No reliable total amount was detected.")
        claim.ai_risk_flags = flags

    return claim


def build_local_dashboard_insights(receipts: list[ProcessedReceipt]) -> DashboardInsights:
    total_receipts = len(receipts)
    total_amount = sum(receipt.claim.amount_myr or 0 for receipt in receipts)
    missing_count = sum(len(receipt.claim.missing_fields) for receipt in receipts)
    review_count = sum(1 for receipt in receipts if receipt.claim.missing_fields or receipt.claim.confidence != "High")
    categories: dict[str, float] = {}
    for receipt in receipts:
        if receipt.claim.amount_myr is not None:
            categories[receipt.claim.category] = categories.get(receipt.claim.category, 0.0) + receipt.claim.amount_myr

    if total_receipts == 0:
        return DashboardInsights(
            batch_summary="No receipts have been processed yet.",
            student_learning_note="Upload receipt images first so the assistant can prepare a claim review dashboard.",
            action_items=["Send at least one receipt image."],
            source="local",
        )

    top_category = max(categories.items(), key=lambda item: item[1])[0] if categories else "Needs review"
    action_items = [
        "Compare every claim row with the original receipt before submission.",
        "Check that the expense purpose matches the society or department activity.",
    ]
    if missing_count:
        action_items.append("Retake or manually edit receipts with missing date, merchant, amount, or payment method.")
    if any(receipt.claim.category == "Miscellaneous" for receipt in receipts):
        action_items.append("Review Miscellaneous categories because item keywords were not strong enough.")

    return DashboardInsights(
        batch_summary=f"This batch has {total_receipts} receipt(s) with detected spending of RM {total_amount:.2f}.",
        student_learning_note=(
            "Petty cash receipts are supporting documents. The claim row is only useful when the date, merchant, "
            "amount, purpose, and original receipt can be checked by a human."
        ),
        action_items=action_items,
        spending_observations=[f"The largest detected category is {top_category}."],
        review_warnings=[f"{review_count} receipt(s) need manual review."] if review_count else ["No receipt is currently flagged as low confidence."],
        source="local",
    )


def build_llm_client(settings: Settings) -> LLMClient:
    provider = settings.llm_provider
    if provider == "ilmu":
        return OpenAICompatibleClient(
            api_key=settings.ilmu_api_key,
            base_url=settings.ilmu_base_url,
            chat_completions_url=settings.ilmu_chat_completions_url,
            model=settings.ilmu_model,
            provider_name="ILMU",
            append_chat_path=True,
        )
    if provider == "openai_compatible":
        return OpenAICompatibleClient(
            api_key=settings.openai_compatible_api_key,
            base_url=settings.openai_compatible_base_url,
            model=settings.openai_compatible_model,
            provider_name="OpenAI-compatible",
        )
    return MockLLMClient()

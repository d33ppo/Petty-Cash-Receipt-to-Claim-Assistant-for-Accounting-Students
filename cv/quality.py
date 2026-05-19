from __future__ import annotations

import cv2
import numpy as np

from extraction.schema import QualityReport


def evaluate_quality(image: np.ndarray) -> QualityReport:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    contrast = float(np.std(gray))
    height, width = gray.shape[:2]

    warnings: list[str] = []
    if blur_score < 80:
        warnings.append("Blurry image detected")
    if brightness < 70:
        warnings.append("Low light image detected")
    if brightness > 210:
        warnings.append("Very bright image detected")
    if contrast < 35:
        warnings.append("Low contrast image detected")
    if min(height, width) < 600:
        warnings.append("Low resolution or cropped receipt warning")

    if any("Blurry" in warning for warning in warnings):
        label = "Blurry"
    elif any("Low light" in warning for warning in warnings):
        label = "Low light"
    elif warnings:
        label = "Needs review"
    else:
        label = "Good"

    return QualityReport(
        label=label,
        blur_score=round(blur_score, 2),
        brightness=round(brightness, 2),
        contrast=round(contrast, 2),
        warnings=warnings,
    )


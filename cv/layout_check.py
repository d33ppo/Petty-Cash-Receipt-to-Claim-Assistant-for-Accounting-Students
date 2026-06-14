from __future__ import annotations

import cv2
import numpy as np


def check_signature_region(
    image: np.ndarray,
    region_box: tuple[int, int, int, int] | None = None,
) -> dict:
    """Check for ink density in a likely signature region.

    This is a simple pixel-density heuristic for document layout field-completeness
    checking, not signature verification.
    """
    height, width = image.shape[:2]

    if region_box is None:
        region_width = max(1, int(width * 0.45))
        region_height = max(1, int(height * 0.20))
        x1 = 0
        y1 = max(0, height - region_height)
        x2 = region_width
        y2 = height
    else:
        x1, y1, x2, y2 = region_box
        x1 = max(0, min(width, x1))
        y1 = max(0, min(height, y1))
        x2 = max(x1 + 1, min(width, x2))
        y2 = max(y1 + 1, min(height, y2))

    crop = image[y1:y2, x1:x2]
    if crop.size == 0:
        return {"signature_present": False, "ink_ratio": 0.0}

    if crop.ndim == 3:
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    else:
        gray = crop

    _, thresholded = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    dark_pixels = float(np.count_nonzero(thresholded == 0))
    total_pixels = float(thresholded.size)
    ink_ratio = dark_pixels / total_pixels if total_pixels else 0.0

    return {"signature_present": ink_ratio > 0.06, "ink_ratio": ink_ratio}

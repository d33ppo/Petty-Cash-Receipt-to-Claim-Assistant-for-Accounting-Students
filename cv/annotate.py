from __future__ import annotations

from pathlib import Path

import cv2

from extraction.schema import OCRBox


def annotate_ocr_regions(image_path: str | Path, boxes: list[OCRBox], output_path: str | Path) -> str | None:
    image = cv2.imread(str(image_path))
    if image is None:
        return None

    for box in boxes:
        if box.confidence < 30 or not box.text.strip():
            continue
        x1, y1 = box.left, box.top
        x2, y2 = box.left + box.width, box.top + box.height  
        if box.confidence >= 70:
            color = (0, 200, 80)    # green — high confidence
        elif box.confidence >= 30:
            color = (0, 165, 255)   # amber — medium confidence
        else:
            color = (50, 50, 220)   # red — low confidence
        cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)

    h, w = image.shape[:2]
    legend_y = h - 10
    cv2.putText(image, "High conf", (10, legend_y), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 200, 80), 1, cv2.LINE_AA)
    cv2.putText(image, "Medium", (100, legend_y), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 165, 255), 1, cv2.LINE_AA)
    cv2.putText(image, "Low conf", (175, legend_y), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (50, 50, 220), 1, cv2.LINE_AA)

    if not boxes:
        cv2.putText(
            image,
            "No OCR regions detected",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 0, 255),
            2,
            cv2.LINE_AA,
        )

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_path), image)
    return str(output_path)


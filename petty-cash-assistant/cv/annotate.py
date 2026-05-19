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
        cv2.rectangle(image, (x1, y1), (x2, y2), (0, 128, 255), 2)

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


from __future__ import annotations


CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Stationery": ["pen", "paper", "file", "stapler", "pencil", "eraser", "notebook"],
    "Printing & Photocopy": ["print", "printing", "photocopy", "binding", "laminate"],
    "Refreshment": ["coffee", "teh", "mineral water", "kuih", "snack", "drink", "beverage"],
    "Meals": ["makan", "meal", "nasi", "restaurant", "food", "lunch", "dinner", "breakfast"],
    "Transport / Grab / Parking": ["grab", "parking", "tol", "toll", "petrol", "fuel", "rapidkl", "taxi"],
    "Office Supplies": ["folder", "ink", "cartridge", "toner", "office", "supplies"],
    "Event Materials": ["marker", "tape", "banner", "decor", "decoration", "lanyard", "booth"],
}


def categorize(text: str) -> tuple[str, str]:
    lowered = text.lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return category, "Matched keyword mapping"
    return "Miscellaneous", "No category keyword matched; needs review"


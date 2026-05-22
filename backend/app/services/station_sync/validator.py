from __future__ import annotations

from datetime import datetime


def validate_id_card(value: str | None) -> bool:
    """Validate one Chinese ID card number."""
    if not value:
        return False
    text = value.strip().upper()
    if len(text) != 18:
        return False
    if not __import__("re").match(r"^\d{17}[\dX]$", text):
        return False

    year = int(text[6:10])
    month = int(text[10:12])
    day = int(text[12:14])
    try:
        date_value = datetime(year, month, day)
    except ValueError:
        return False
    if date_value.year != year or date_value.month != month or date_value.day != day:
        return False

    weights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
    codes = ["1", "0", "X", "9", "8", "7", "6", "5", "4", "3", "2"]
    total = sum(int(text[i]) * weights[i] for i in range(17))
    return codes[total % 11] == text[17]


def format_exam_time(value: str | None) -> dict[str, str]:
    """Convert a datetime text into date and period."""
    if not value:
        return {"time": "", "timeQuan": ""}
    date_part, _, time_part = value.partition(" ")
    hour = int((time_part.split(":")[0] if time_part else "0") or 0)
    return {"time": date_part, "timeQuan": "上午" if hour < 12 else "下午"}

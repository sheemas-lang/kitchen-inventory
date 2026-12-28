"""Input checks shared by the inventory modules."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

QUANT = Decimal("0.001")


class InputError(ValueError):
    """A kitchen entry that should be rejected with a message."""


def D(value) -> Decimal:
    if isinstance(value, Decimal):
        number = value
    else:
        number = Decimal(str(value))
    return number.quantize(QUANT, rounding=ROUND_HALF_UP)


def fmt_qty(value) -> str:
    text = format(D(value), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def format_date(value) -> str:
    if isinstance(value, str):
        value = date.fromisoformat(value)
    return value.strftime("%d %b %Y")


def clean_text(value, label: str, max_length: int = 80) -> str:
    text = "" if value is None else str(value).strip()
    if not text:
        raise InputError(f"{label} is required.")
    if len(text) > max_length:
        raise InputError(f"{label} must be {max_length} characters or fewer.")
    return text


def parse_quantity(value, label: str = "Quantity", allow_zero: bool = False) -> Decimal:
    if value is None or str(value).strip() == "":
        raise InputError(f"{label} is required.")
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise InputError(f"{label} must be a number.") from exc
    number = number.quantize(QUANT, rounding=ROUND_HALF_UP)
    if allow_zero and number < 0:
        raise InputError(f"{label} cannot be negative.")
    if not allow_zero and number <= 0:
        raise InputError(f"{label} must be greater than zero.")
    return number


def parse_date(value, label: str) -> date:
    if value is None or str(value).strip() == "":
        raise InputError(f"{label} is required.")
    raw = str(value).strip()
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError as exc:
        raise InputError(f"{label} must be a valid date.") from exc


def parse_whole_number(value, label: str, minimum: int, maximum: int = 3650) -> int:
    if value is None or str(value).strip() == "":
        raise InputError(f"{label} is required.")
    try:
        number = int(str(value).strip())
    except ValueError as exc:
        raise InputError(f"{label} must be a whole number.") from exc
    if number < minimum or number > maximum:
        raise InputError(f"{label} must be between {minimum} and {maximum}.")
    return number


def check_dates(purchase_date: date, expiry_date: date) -> None:
    if expiry_date < purchase_date:
        raise InputError("Expiry date cannot be earlier than the purchase date.")

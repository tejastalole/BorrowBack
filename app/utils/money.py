"""Decimal-safe monetary conversion and formatting utilities (stored in integer paise)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


CURRENCY_SYMBOLS = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
}


def rupees_to_paise(amount: str | int | float | Decimal) -> int:
    """Convert a rupee amount into integer paise with strict validation."""
    if amount is None or isinstance(amount, bool):
        raise ValueError("Amount is required.")
    try:
        dec = Decimal(str(amount).strip().replace(",", ""))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Enter a valid numeric amount.") from exc

    if not dec.is_finite():
        raise ValueError("Enter a finite numeric amount.")

    # Reject amounts with more than 2 decimal places instead of silently truncating
    scaled = dec * Decimal("100")
    if scaled != scaled.to_integral_value(rounding=ROUND_HALF_UP):
        raise ValueError("Amount cannot have more than 2 decimal places.")

    return int(scaled)


def paise_to_rupees(paise: int | None) -> float:
    """Convert integer paise to a floating-point rupee value for JSON/charts."""
    if paise is None:
        return 0.0
    return float((Decimal(int(paise)) / Decimal("100")).quantize(Decimal("0.01")))


def paise_to_decimal_str(paise: int | None) -> str:
    """Convert integer paise to an exact 2-decimal string (e.g., '1500.00')."""
    val = Decimal(int(paise or 0)) / Decimal("100")
    return f"{val:.2f}"


def _format_indian_number(integer_part: str) -> str:
    """Format digits using the Indian numbering system (e.g., 1,25,000)."""
    if len(integer_part) <= 3:
        return integer_part
    last_three = integer_part[-3:]
    rest = integer_part[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return ",".join(groups) + "," + last_three


def format_currency(paise: int | None, currency: str = "INR") -> str:
    """Format integer paise as a human-readable currency string."""
    amount = int(paise or 0)
    sign = "-" if amount < 0 else ""
    abs_paise = abs(amount)
    rupees_whole = abs_paise // 100
    rem_paise = abs_paise % 100
    symbol = CURRENCY_SYMBOLS.get((currency or "INR").upper(), "₹")

    if (currency or "INR").upper() == "INR":
        formatted_int = _format_indian_number(str(rupees_whole))
    else:
        formatted_int = f"{rupees_whole:,}"

    if rem_paise == 0:
        return f"{sign}{symbol}{formatted_int}"
    return f"{sign}{symbol}{formatted_int}.{rem_paise:02d}"

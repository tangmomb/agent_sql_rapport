"""Afficher nombres et dates à la française dans le rapport et les graphiques."""

import math
import re

NBSP = " "
# Colonnes dont les entiers sont des identifiants ou des années : jamais groupés.
IDENTIFIER_COLUMN = re.compile(
    r"(^|[_\s])(id|ids|code|codes|cep|zip|annee|année|annees|années|year|years)($|[_\s])",
    re.IGNORECASE,
)


def french_number(value: int | float, *, column: str = "") -> str:
    """Grouper les milliers à partir de 10 000 et écrire la virgule décimale."""
    if isinstance(value, bool) or (isinstance(value, float) and not math.isfinite(value)):
        return str(value)
    if isinstance(value, int):
        if IDENTIFIER_COLUMN.search(column) or abs(value) < 10_000:
            return str(value)
        return f"{value:,}".replace(",", NBSP)
    decimals = 2 if abs(value) >= 1 else 4
    text = f"{value:,.{decimals}f}".rstrip("0").rstrip(".")
    integer, _, fraction = text.partition(".")
    if abs(value) < 10_000:
        integer = integer.replace(",", "")
    integer = integer.replace(",", NBSP)
    if integer in {"-0", ""}:
        integer = "0"
    return f"{integer},{fraction}" if fraction else integer


ISO_DATE = re.compile(
    r"(\d{4})-(\d{2})-(\d{2})"
    r"(?:[T ](\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}(?::?\d{2})?)?)?"
)


def french_value(value: str | int | float | None, *, column: str = "") -> str | None:
    """Version française d'une valeur SQL, ou None pour garder son écriture d'origine."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return french_number(value, column=column)
    if isinstance(value, str) and (match := ISO_DATE.fullmatch(value.strip())):
        year, month, day, hour, minute = match.groups()
        date = f"{day}/{month}/{year}"
        return f"{date} {hour}:{minute}" if hour and (hour, minute) != ("00", "00") else date
    return None

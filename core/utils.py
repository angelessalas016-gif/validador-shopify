"""Utilidades puras (sin streamlit)."""
from __future__ import annotations
import math, re, unicodedata
import pandas as pd

_NUM_TXT = re.compile(r"^\s*\$?\s*-?[\d,]*\.?\d+\s*$")


def is_blank(v) -> bool:
    """Vacío = NaN/None o texto con solo espacios (incluye espacio duro \xa0)."""
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    try:
        if pd.isna(v):
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(v, str) and v.replace("\xa0", " ").strip() == ""


def blank_mask(s: pd.Series) -> pd.Series:
    return s.map(is_blank)


def parse_number(v):
    """Devuelve (numero|None, tipo) con tipo en {'num','texto_num','no_num','vacio'}."""
    if is_blank(v):
        return None, "vacio"
    if isinstance(v, bool):
        return None, "no_num"
    if isinstance(v, (int, float)):
        return float(v), "num"
    s = str(v).replace("\xa0", " ").strip()
    if _NUM_TXT.match(s):
        try:
            return float(s.replace("$", "").replace(",", "").replace(" ", "")), "texto_num"
        except ValueError:
            pass
    return None, "no_num"


def more_than_2_decimals(x: float) -> bool:
    return abs(x * 100 - round(x * 100)) > 1e-6


def text(v) -> str:
    return "" if is_blank(v) else str(v)


def norm_key(v) -> str:
    """Clave de comparación: sin acentos, mayúsculas, espacios colapsados."""
    s = unicodedata.normalize("NFKD", text(v).replace("\xa0", " "))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().upper()


def slugify(v) -> str:
    s = norm_key(v).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")

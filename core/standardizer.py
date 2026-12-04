"""Estandarización SEGURA con bitácora antes/después.

Solo transforma formato (espacios, mayúsculas, nombres de opción, decimales, typos conocidos,
guiones). Duplicados, campos vacíos y errores de precio NO se corrigen aquí: solo se reportan.
"""
from __future__ import annotations
import pandas as pd

from . import config as C
from .utils import is_blank, more_than_2_decimals, parse_number, slugify, text
from .validators import canonical_option_names, option_key

LOG_COLUMNS = ["fila_excel", "handle", "campo", "regla", "antes", "despues"]


class _Log:
    def __init__(self, df):
        self.df, self.rows = df, []

    def set(self, idx, campo, regla, new):
        old = self.df.at[idx, campo]
        if (is_blank(old) and is_blank(new)) or (type(old) is type(new) and old == new):
            return
        self.rows.append({"fila_excel": int(self.df.at[idx, C.ROW_COL]), "handle": text(self.df.at[idx, "Handle"]),
                          "campo": campo, "regla": regla, "antes": text(old) if not isinstance(old, str) else old,
                          "despues": text(new)})
        self.df.at[idx, campo] = new


def standardize(df: pd.DataFrame, options: dict | None = None, typos: dict | None = None):
    """Devuelve (df_estandarizado, bitácora DataFrame). No modifica el df de entrada."""
    opt = {**C.STANDARDIZE_DEFAULTS, **(options or {})}
    typos = C.DEFAULT_TYPOS if typos is None else typos
    df = df.copy()
    if "Handle" not in df.columns:
        df["Handle"] = None
    log = _Log(df)
    cols = [c for c in df.columns if c != C.ROW_COL]

    if opt["trim"]:
        for c in cols:
            for idx, v in df[c].items():
                if not isinstance(v, str):
                    continue
                if c == "Body HTML":
                    new = v.strip()
                else:
                    new = " ".join(v.replace("\xa0", " ").split())
                if new != v:
                    log.set(idx, c, "Quitar espacios sobrantes", new if new else None)

    if opt["upper"]:
        for c in C.UPPER_COLS:
            if c not in df.columns:
                continue
            for idx, v in df[c].items():
                if isinstance(v, str) and v.strip() and v != v.strip().upper():
                    log.set(idx, c, "MAYÚSCULAS", v.strip().upper())

    if opt["options"]:
        canon = canonical_option_names(df)
        for c in C.OPTION_NAME_COLS:
            if c not in df.columns:
                continue
            for idx, v in df[c].items():
                if is_blank(v):
                    continue
                want = canon.get(option_key(v))
                if want and str(v).strip() != want:
                    log.set(idx, c, "Unificar nombre de opción (forma más frecuente)", want)

    if opt["numbers"]:
        for c in [C.PRICE, C.COST, C.WEIGHT]:
            if c not in df.columns:
                continue
            for idx, v in df[c].items():
                num, kind = parse_number(v)
                if kind == "texto_num" or (kind == "num" and (more_than_2_decimals(num) or isinstance(v, int))):
                    new = round(num, 2)
                    if kind == "texto_num" or more_than_2_decimals(num):
                        log.set(idx, c, "Número con 2 decimales", new)
                    else:
                        df.at[idx, c] = float(new)   # int -> float, sin cambio de valor (no se registra)

    if "Title" in df.columns and (opt["typos"] or opt["dashes"]):
        for idx, v in df["Title"].items():
            if not isinstance(v, str):
                continue
            new = v
            if opt["typos"]:
                for bad, good in typos.items():
                    if bad and bad in new:
                        new = new.replace(bad, good)
                if new != v:
                    log.set(idx, "Title", "Corregir typo conocido", new)
                    v = new
            if opt["dashes"]:
                for d, r in C.DASHES.items():
                    new = new.replace(d, r)
                if new != v:
                    log.set(idx, "Title", "Unificar guiones", new)

    if opt["handle"]:
        for idx, v in df["Handle"].items():
            if not is_blank(v):
                s = slugify(v)
                if s != v:
                    log.set(idx, "Handle", "Normalizar Handle (¡crea producto nuevo si ya existe en Shopify!)", s)

    return df, pd.DataFrame(log.rows, columns=LOG_COLUMNS)

"""Cálculo de precio: variant price = costo (USD) × TC × factor × (1 + IVA), a 2 decimales.

Los tres parámetros son SUPUESTOS editables. El archivo solo identifica su producto
(el "factor efectivo" precio/costo), no cada parámetro por separado.
"""
from __future__ import annotations
from dataclasses import dataclass
import pandas as pd

from . import config as C
from .utils import is_blank, norm_key, parse_number, text


@dataclass
class PriceParams:
    tc: float = C.DEFAULT_TC
    factor: float = C.DEFAULT_FACTOR
    iva_pct: float = C.DEFAULT_IVA_PCT
    tol_pct: float = C.DEFAULT_TOLERANCE_PCT

    @property
    def multiplier(self) -> float:
        return self.tc * self.factor * (1 + self.iva_pct / 100)

    def formula(self) -> str:
        return (f"precio = costo × {self.tc:,.4f} (TC) × {self.factor:,.4f} (factor) × "
                f"(1 + {self.iva_pct:g}%) = costo × {self.multiplier:,.5f}")


def calc_price(cost, params: PriceParams):
    num, _ = parse_number(cost)
    return None if num is None else round(num * params.multiplier, 2)


def preview(df: pd.DataFrame, params: PriceParams, n: int = 5) -> pd.DataFrame:
    """Vista previa: costo, precio actual, precio calculado y factor efectivo."""
    rows = []
    for _, r in df.iterrows():
        c, _ = parse_number(r.get(C.COST))
        if c is None or c <= 0:
            continue
        p, _ = parse_number(r.get(C.PRICE))
        calc = round(c * params.multiplier, 2)
        rows.append({"fila_excel": r.get(C.ROW_COL), "sku": text(r.get(C.SKU)), "vendor": text(r.get("Vendor")),
                     "costo_usd": c, "precio_actual": p, "precio_calculado": calc,
                     "factor_actual": round(p / c, 5) if p else None,
                     "factor_calculado": round(calc / c, 5),
                     "dif_%": round(100 * (calc / p - 1), 3) if p else None})
        if len(rows) >= n:
            break
    return pd.DataFrame(rows)


def factor_by_vendor(df: pd.DataFrame, params: PriceParams) -> pd.DataFrame:
    """¿La fórmula reproduce los precios existentes? Factor efectivo por Vendor vs esperado."""
    recs = []
    for _, r in df.iterrows():
        p, _ = parse_number(r.get(C.PRICE)); c, _ = parse_number(r.get(C.COST))
        if p and c and c > 0:
            recs.append((norm_key(r.get("Vendor")), p / c))
    if not recs:
        return pd.DataFrame(columns=["vendor", "variantes", "factor_mediano", "min", "max",
                                     "esperado", "dif_%", "cuadra", "tc_x_factor_implicito"])
    f = pd.DataFrame(recs, columns=["vendor", "fac"])
    g = f.groupby("vendor")["fac"].agg(variantes="count", factor_mediano="median", min="min", max="max").reset_index()
    g["esperado"] = params.multiplier
    g["dif_%"] = 100 * (g["factor_mediano"] / params.multiplier - 1)
    g["cuadra"] = g["dif_%"].abs() <= params.tol_pct
    g["tc_x_factor_implicito"] = g["factor_mediano"] / (1 + params.iva_pct / 100)
    return g.sort_values("factor_mediano", ascending=False).round(5).reset_index(drop=True)


def recalc_prices(df: pd.DataFrame, params: PriceParams, only_mask=None):
    """Recalcula variant price donde hay costo numérico. Devuelve (df, bitácora)."""
    df = df.copy()
    log = []
    for idx in df.index:
        if only_mask is not None and not only_mask[idx]:
            continue
        c, _ = parse_number(df.at[idx, C.COST]) if C.COST in df.columns else (None, None)
        if c is None or c <= 0:
            continue
        new = round(c * params.multiplier, 2)
        old = df.at[idx, C.PRICE] if C.PRICE in df.columns else None
        if is_blank(old) or parse_number(old)[0] != new:
            df.at[idx, C.PRICE] = new
            log.append({"fila_excel": int(df.at[idx, C.ROW_COL]), "handle": text(df.at[idx, "Handle"]),
                        "campo": C.PRICE, "regla": "Recalcular precio (TC × factor × IVA)",
                        "antes": text(old), "despues": f"{new:.2f}"})
    return df, log

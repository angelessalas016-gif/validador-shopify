"""Reportes y descargas: Excel (Productos Mirna lista para importar + Resumen + Incidencias +
Cambios aplicados), CSV procesado, CSV de incidencias y estimación de ahorro de tiempo."""
from __future__ import annotations
import io
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import config as C


def export_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Solo las columnas de la plantilla, en el mismo orden (sin _fila ni columnas auxiliares)."""
    out = df.copy()
    for c in C.TEMPLATE_COLUMNS:
        if c not in out.columns:
            out[c] = None
    return out[C.TEMPLATE_COLUMNS]


def time_savings(n_rows: int, seconds_per_row: float, auto_seconds: float) -> dict:
    """SUPUESTO: revisión manual = filas × segundos por fila. Lo automático se mide."""
    manual_h = n_rows * seconds_per_row / 3600
    return {"manual_horas": round(manual_h, 2), "auto_segundos": round(auto_seconds, 2),
            "ahorro_horas": round(manual_h - auto_seconds / 3600, 2),
            "ahorro_pct": round(100 * (1 - auto_seconds / (manual_h * 3600)), 2) if manual_h else 0.0}


def summary_table(summary_before: dict, summary_after: dict, savings: dict, params, n_changes: int,
                  source_name: str, kind: str) -> pd.DataFrame:
    rows = [
        ("Archivo", source_name, ""), ("Tipo detectado", kind, ""),
        ("Filas", summary_after["filas"], ""), ("Productos (Handles)", summary_after["productos"], ""),
        ("Variantes", summary_after["variantes"], ""),
        ("Incidencias críticas (antes → después)", summary_before["criticas"], summary_after["criticas"]),
        ("Advertencias (antes → después)", summary_before["advertencias"], summary_after["advertencias"]),
        ("Info (antes → después)", summary_before["info"], summary_after["info"]),
        ("% filas sin incidencias (antes → después)", summary_before["pct_filas_sin_problemas"], summary_after["pct_filas_sin_problemas"]),
        ("% filas sin críticas (antes → después)", summary_before["pct_filas_sin_criticas"], summary_after["pct_filas_sin_criticas"]),
        ("Cambios de estandarización aplicados", n_changes, ""),
        ("Fórmula de precio (SUPUESTOS)", params.formula(), ""),
        ("Tolerancia del factor", f"±{params.tol_pct:g}%", ""),
        ("Revisión manual estimada (h, SUPUESTO)", savings["manual_horas"], ""),
        ("Tiempo automatizado (s, medido)", savings["auto_segundos"], ""),
        ("Ahorro estimado (h)", savings["ahorro_horas"], ""),
    ]
    return pd.DataFrame(rows, columns=["Indicador", "Valor", "Después"])


def _format_sheet(ws, widths=None, wrap_cols=()):
    hdr = PatternFill("solid", fgColor="1F3B5C")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = hdr
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions
    for i, col in enumerate(ws.iter_cols(min_row=1, max_row=min(ws.max_row, 200)), start=1):
        name = str(col[0].value or "")
        w = (widths or {}).get(name)
        if w is None:
            lens = [len(str(c.value)) for c in col if c.value is not None]
            w = min(max([len(name)] + lens) + 2, 60)
        ws.column_dimensions[get_column_letter(i)].width = w
        if name in wrap_cols:
            for c in col[1:]:
                c.alignment = Alignment(wrap_text=True, vertical="top")


def build_excel(df_std: pd.DataFrame, summary: pd.DataFrame, issues: pd.DataFrame,
                changes: pd.DataFrame, extra: dict | None = None) -> bytes:
    buf = io.BytesIO()
    prod = export_frame(df_std)
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        prod.to_excel(xw, sheet_name=C.TEMPLATE_SHEET, index=False)
        summary.to_excel(xw, sheet_name="Resumen", index=False)
        issues.to_excel(xw, sheet_name="Incidencias", index=False)
        changes.to_excel(xw, sheet_name="Cambios aplicados", index=False)
        for name, frame in (extra or {}).items():
            frame.to_excel(xw, sheet_name=name[:31], index=False)
        wb = xw.book
        ws = wb[C.TEMPLATE_SHEET]
        # Precios/costos/peso con 2 decimales visibles
        for name in (C.PRICE, C.COST, C.WEIGHT):
            j = C.TEMPLATE_COLUMNS.index(name) + 1
            for row in ws.iter_rows(min_row=2, min_col=j, max_col=j):
                for c in row:
                    if isinstance(c.value, (int, float)):
                        c.number_format = "0.00"
        _format_sheet(ws, widths={"Body HTML": 40, "Image Src": 40, "Ficha técnica": 30})
        _format_sheet(wb["Resumen"], widths={"Indicador": 45, "Valor": 70, "Después": 14})
        _format_sheet(wb["Incidencias"], widths={"detalle": 60, "sugerencia": 40, "valor_actual": 30},
                      wrap_cols=("detalle",))
        sev_fill = {"Crítico": "F8D0D0", "Advertencia": "FDEBC0", "Info": "EDEDED"}
        if len(issues):
            j = list(issues.columns).index("severidad") + 1
            for row in wb["Incidencias"].iter_rows(min_row=2, min_col=j, max_col=j):
                for c in row:
                    if c.value in sev_fill:
                        c.fill = PatternFill("solid", fgColor=sev_fill[c.value])
        _format_sheet(wb["Cambios aplicados"], widths={"antes": 45, "despues": 45})
        for name in (extra or {}):
            _format_sheet(wb[name[:31]])
    return buf.getvalue()


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    """UTF-8 con BOM para que Excel abra bien acentos y la ñ."""
    return df.to_csv(index=False).encode("utf-8-sig")

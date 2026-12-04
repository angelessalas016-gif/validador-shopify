"""Obtención tabular con pandas: Excel (.xlsx, varias hojas) y CSV (codificaciones/separadores).

Todo se lee con dtype=object para no perder formatos (un precio guardado como texto debe
seguir siendo texto para poder detectarlo).
"""
from __future__ import annotations
import csv, io
from dataclasses import dataclass, field
import pandas as pd

from . import config as C
from .utils import is_blank, norm_key

ENCODINGS = ["utf-8-sig", "utf-8", "cp1252", "latin-1"]


@dataclass
class LoadResult:
    kind: str                       # "plantilla" | "proveedor" | "desconocido"
    sheet: str
    data: pd.DataFrame              # con columna _fila
    references: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    score_template: float = 0.0
    score_supplier: float = 0.0


def github_raw(url: str) -> str:
    """Convierte un enlace github.com/.../blob/... al enlace raw descargable."""
    if "github.com" in url and "/blob/" in url:
        url = url.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
    return url


def read_csv_any(raw: bytes) -> pd.DataFrame:
    last = None
    for enc in ENCODINGS:
        try:
            text = raw.decode(enc)
        except UnicodeDecodeError as e:
            last = e
            continue
        try:
            sep = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|").delimiter
        except csv.Error:
            sep = ","
        return pd.read_csv(io.StringIO(text), sep=sep, dtype=object, keep_default_na=False,
                           na_values=[""])
    raise ValueError(f"No se pudo decodificar el CSV: {last}")


def read_any(src, name: str | None = None) -> dict[str, pd.DataFrame]:
    """Lee ruta, URL, bytes o archivo subido. Devuelve {nombre_hoja: DataFrame}."""
    name = name or (src if isinstance(src, str) else getattr(src, "name", "archivo"))
    lower = str(name).lower()
    if isinstance(src, str) and src.startswith("http"):
        src = github_raw(src)
    if hasattr(src, "read"):
        src = src.read()
    if lower.endswith(".pdf"):
        from .pdf_extract import pdf_to_dataframe
        raw = src if isinstance(src, (bytes, bytearray)) else open(src, "rb").read()
        return {"PDF": pdf_to_dataframe(raw)}
    if lower.endswith((".csv", ".txt")):
        if isinstance(src, str) and src.startswith("http"):
            import urllib.request
            src = urllib.request.urlopen(src).read()
        raw = src if isinstance(src, (bytes, bytearray)) else open(src, "rb").read()
        return {"CSV": read_csv_any(raw)}
    fh = io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src
    return pd.read_excel(fh, sheet_name=None, dtype=object, engine="openpyxl")


def _match_score(columns, targets) -> float:
    cols = {norm_key(c) for c in columns}
    return sum(norm_key(t) in cols for t in targets) / len(targets)


def supplier_score(columns) -> float:
    cols = [norm_key(c) for c in columns]
    hits = 0
    for syns in C.SUPPLIER_SYNONYMS.values():
        if any(norm_key(s) == c for s in syns for c in cols):
            hits += 1
    return hits / len(C.SUPPLIER_SYNONYMS)


def add_row_numbers(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.insert(0, C.ROW_COL, range(2, len(df) + 2))   # fila 1 = encabezado en Excel
    return df


def drop_trailing_blank_rows(df: pd.DataFrame) -> pd.DataFrame:
    data_cols = [c for c in df.columns if c != C.ROW_COL]
    filled = df[data_cols].apply(lambda col: ~col.map(is_blank)).any(axis=1)
    if not filled.any():
        return df.iloc[0:0]
    last = filled[filled].index[-1]
    return df.loc[:last]


def load_references(sheets: dict) -> tuple[dict, list]:
    """Lee Tipos, Categorias y Unidades de medida. Devuelve (refs, avisos)."""
    refs, warns = {}, []
    by_key = {norm_key(k): k for k in sheets}
    t = by_key.get(norm_key(C.REF_SHEETS["tipos"]))
    if t is not None:
        df = sheets[t].iloc[:, :3].copy()
        df.columns = ["Tipo", "Subtipo 1", "Subtipo 2"]
        refs["tipos"] = df
    else:
        warns.append("No se encontró la hoja 'Tipos': se omite la validación de jerarquía de tipos.")
    c = by_key.get(norm_key(C.REF_SHEETS["categorias"]))
    if c is not None:
        df = sheets[c].iloc[:, :4].copy()
        df.columns = ["Categoria", "Subcategoria 1", "Subcategoria 2", "GID"]
        refs["categorias"] = df
    else:
        warns.append("No se encontró la hoja 'Categorias': se omite la validación de categorías/GID.")
    u = by_key.get(norm_key(C.REF_SHEETS["unidades"]))
    if u is not None:
        # La hoja no tiene encabezado: su primera celda ("PIEZA") es una unidad válida.
        sh = sheets[u]
        vals = [sh.columns[0]] + sh.iloc[:, 0].tolist()
        refs["unidades"] = sorted({norm_key(v) for v in vals if not is_blank(v) and not str(v).startswith("Unnamed")})
    else:
        refs["unidades"] = list(C.FALLBACK_UNITS)
        warns.append("No se encontró 'Unidades de medida': se usa la lista de respaldo de config.py.")
    return refs, warns


def load(src, name: str | None = None, ref_src=None) -> LoadResult:
    """Carga un archivo, detecta si es plantilla o catálogo de proveedor y prepara los datos.

    ref_src: archivo alterno de donde tomar las hojas de referencia (para catálogos de
    proveedor, que no las traen)."""
    sheets = read_any(src, name)
    scored = []
    for sh, df in sheets.items():
        if norm_key(sh) in {norm_key(v) for v in C.REF_SHEETS.values()}:
            continue
        scored.append((_match_score(df.columns, C.TEMPLATE_COLUMNS), supplier_score(df.columns), sh))
    if not scored:
        raise ValueError("El archivo no contiene hojas de datos.")
    st, ss, sheet = max(scored, key=lambda x: (x[0], x[1]))
    if st < C.TEMPLATE_MATCH_THRESHOLD:  # quizá es proveedor
        ss, st, sheet = max(((b, a, s) for a, b, s in scored))
    kind = ("plantilla" if st >= C.TEMPLATE_MATCH_THRESHOLD
            else "proveedor" if ss >= 0.5 else "desconocido")
    warnings = []
    df = sheets[sheet]
    df.columns = [str(c).strip() for c in df.columns]
    df = add_row_numbers(df)
    df = drop_trailing_blank_rows(df)
    if kind == "plantilla":
        missing = [c for c in C.TEMPLATE_COLUMNS if c not in df.columns]
        if missing:
            warnings.append(f"Faltan {len(missing)} columnas de la plantilla (se agregan vacías): {', '.join(missing)}")
            for c in missing:
                df[c] = None
        extra = [c for c in df.columns if c not in C.TEMPLATE_COLUMNS and c != C.ROW_COL]
        if extra:
            warnings.append(f"Columnas no reconocidas (se conservan pero no se exportan): {', '.join(extra)}")
    elif kind == "desconocido":
        warnings.append("No se reconoce el formato (ni plantilla ni catálogo de proveedor).")
    ref_sheets = sheets
    if ref_src is not None and kind != "plantilla":
        ref_sheets = read_any(ref_src)
    refs, rw = load_references(ref_sheets)
    if kind == "plantilla":
        warnings += rw
    return LoadResult(kind, sheet, df, refs, warnings, st, ss)

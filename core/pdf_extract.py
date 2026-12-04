"""Extracción opcional de catálogos de proveedor en PDF -> DataFrame (requiere pdfplumber).

El PDF de FYNE tiene encabezados encimados ("UnidadComFparbaricante") y celdas pegadas
("(Sold in Pairs)PZA"), así que extraer texto línea a línea pierde columnas. Aquí se asigna
cada CARÁCTER a una columna según su coordenada x; los inicios de columna se descubren
como posiciones x donde casi todas las filas de datos empiezan una palabra.
"""
from __future__ import annotations
import io
import re
from collections import Counter, defaultdict
import pandas as pd

try:
    import pdfplumber  # noqa: F401
    HAS_PDF = True
except ImportError:  # la app sigue funcionando con Excel/CSV
    HAS_PDF = False


def _lines(chars, tol=2.0):
    rows = defaultdict(list)
    for c in chars:
        rows[round(c["top"] / tol)].append(c)
    return [sorted(v, key=lambda c: c["x0"]) for _, v in sorted(rows.items())]


def _word_starts(line, gap=1.5):
    starts, prev = [], None
    for c in line:
        if c["text"].strip() and (prev is None or c["x0"] - prev["x1"] > gap or not prev["text"].strip()):
            starts.append(c["x0"])
        prev = c
    return starts


DEFAULT_HEADERS = ["SKU", "Articulo", "UnidadCompra", "Fabricante", "GrupoArticulos",
                   "Moneda", "Costo", "PÚBLICO"]


def _header_starts(header, names):
    """Ubica el inicio x de cada nombre de columna aunque los encabezados estén encimados:
    se busca cada nombre como subsecuencia de caracteres (en orden x) no usados."""
    chars = [c for c in sorted(header, key=lambda c: c["x0"]) if c["text"].strip()]
    used, starts, floor = set(), [], -1.0
    for name in names:
        pos, first = 0, None
        for i, c in enumerate(chars):
            if i in used or c["x0"] < floor or pos >= len(name):
                continue
            if c["text"] == name[pos]:
                if first is None:
                    first = c["x0"]
                used.add(i)
                pos += 1
        if pos < len(name) or first is None:
            return None
        starts.append(first)
        floor = first
    return starts


def _gap_starts(header):
    return _word_starts(sorted(header, key=lambda c: c["x0"]))


def pdf_to_dataframe(src, headers=None) -> pd.DataFrame:
    """Lee un PDF tabular de proveedor y devuelve un DataFrame con texto (dtype=object)."""
    if not HAS_PDF:
        raise ImportError("Para leer PDF instala pdfplumber; o exporta el catálogo a Excel/CSV.")
    import pdfplumber
    headers = headers or DEFAULT_HEADERS
    fh = io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src
    header, data = None, []
    with pdfplumber.open(fh) as pdf:
        for page in pdf.pages:
            for ln in _lines(page.chars):
                if header is None:
                    header = ln
                elif ln:
                    data.append(ln)
    starts = _header_starts(header, headers)
    names = list(headers)
    if starts is None:  # encabezado distinto: usar huecos entre palabras del encabezado
        starts = _gap_starts(header)
        names = [f"col_{i+1}" for i in range(len(starts))]
    edges = [s - 2.0 for s in starts]

    def cut(ln):
        cells = [""] * len(edges)
        prev = None
        for c in ln:
            i = 0
            for j, e in enumerate(edges):
                if c["x0"] >= e:
                    i = j
            if prev is not None and prev[0] == i and c["x0"] - prev[1] > 1.5:
                cells[i] += " "
            cells[i] += c["text"]
            prev = (i, c["x1"])
        cells = [re.sub(r"\s{2,}", " ", x).strip() for x in cells]
        # Celdas pegadas: ")PZA" -> el ")" pertenece a la celda anterior
        for j in range(1, len(cells)):
            while cells[j][:1] in (")", "]") and cells[j - 1].count("(") > cells[j - 1].count(")"):
                cells[j - 1] += cells[j][0]
                cells[j] = cells[j][1:].strip()
        return cells

    df = pd.DataFrame([cut(ln) for ln in data], columns=names, dtype=object)
    for col in df.columns:  # montos "$ 1 ,885.00" -> "1885.00" (texto; pandas/validadores lo convierten)
        if df[col].astype(str).str.startswith("$").mean() > 0.8:
            df[col] = df[col].str.replace(r"[\s$,]", "", regex=True)
    return df.replace({"": None})

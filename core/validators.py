"""Reglas de validación en 5 familias. Cada incidencia es localizable por su fila de Excel.

Solo se REPORTA: nada de este módulo modifica los datos.
Columnas de la tabla de incidencias: ver ISSUE_COLUMNS.
"""
from __future__ import annotations
import re
from collections import Counter
import numpy as np
import pandas as pd

from . import config as C
from .pricing import PriceParams
from .utils import is_blank, more_than_2_decimals, norm_key, parse_number, slugify, text

ISSUE_COLUMNS = ["fila_excel", "handle", "sku", "familia", "regla", "campo", "detalle",
                 "severidad", "valor_actual", "sugerencia"]

URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.I)
IMG_EXT_RE = re.compile(r"\.(?:png|jpe?g|webp|gif|avif|svg)(?:$|[?#])", re.I)
GID_RE = re.compile(r"^gid://shopify/TaxonomyCategory/[a-z]{2}(?:-\d+)*$")
HTML_RE = re.compile(r"<\s*[a-zA-Z][^>]*>")
HANDLE_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class _Collector:
    def __init__(self, df):
        self.df = df
        self.rows = []

    def add(self, idx, familia, regla, campo, detalle, severidad, valor=None, sugerencia=""):
        r = self.df.loc[idx]
        self.rows.append({
            "fila_excel": int(r[C.ROW_COL]), "handle": text(r.get("Handle")),
            "sku": text(r.get(C.SKU)), "familia": familia, "regla": regla, "campo": campo,
            "detalle": detalle, "severidad": severidad,
            "valor_actual": "" if valor is None else (text(valor) if not isinstance(valor, float) else repr(valor)),
            "sugerencia": sugerencia,
        })


# --------------------------------------------------------------------------- utilidades
def _has(df, col):
    return col in df.columns


def variant_mask(df) -> pd.Series:
    """Fila de variante = trae SKU, precio, costo o un valor de opción."""
    m = pd.Series(False, index=df.index)
    for c in [C.SKU, C.PRICE, C.COST, "Option1 Value"]:
        if _has(df, c):
            m |= ~df[c].map(is_blank)
    return m


def first_row_mask(df) -> pd.Series:
    """Primera fila de cada producto (primer Handle no vacío)."""
    h = df["Handle"].map(lambda v: norm_key(v) if not is_blank(v) else None)
    return h.notna() & ~h.duplicated()


def option_key(v) -> str:
    k = norm_key(v)
    return k[:-1] if len(k) > 3 and k.endswith("S") else k


def canonical_option_names(df) -> dict:
    """Forma más frecuente en el propio archivo para cada nombre de opción (COLOR/Color...)."""
    cnt = Counter()
    for c in C.OPTION_NAME_COLS:
        if _has(df, c):
            cnt.update(text(v).strip() for v in df[c] if not is_blank(v))
    groups = {}
    for name, n in cnt.items():
        groups.setdefault(option_key(name), []).append((n, name))
    return {k: max(v)[1] for k, v in groups.items()}


def expected_factor(params: PriceParams, vendor: str, vendor_factors: dict | None):
    if vendor_factors and norm_key(vendor) in vendor_factors:
        return vendor_factors[norm_key(vendor)], "factor del Vendor configurado"
    return params.multiplier, "TC × factor × (1+IVA)"


# --------------------------------------------------------------------------- 1. duplicados
def check_duplicates(df, col: _Collector):
    F = "Duplicados"
    data_cols = [c for c in df.columns if c != C.ROW_COL]
    # Fila completamente idéntica
    sig = pd.Series(["\x1f".join("" if is_blank(v) else str(v).strip() for v in row)
                     for row in df[data_cols].itertuples(index=False)], index=df.index)
    first_of = {}
    for idx, s in sig.items():
        if s in first_of:
            col.add(idx, F, "Fila completamente idéntica", "(fila)",
                    f"Copia exacta de la fila {int(df.at[first_of[s], C.ROW_COL])}", "Crítico",
                    sugerencia="Eliminar la copia")
        else:
            first_of[s] = idx
    dup_rows = set(sig.index[sig.duplicated(keep="first")])

    # SKU repetido
    if _has(df, C.SKU):
        seen = {}
        for idx, v in df[C.SKU].items():
            k = None if is_blank(v) else norm_key(v)
            if k is None or idx in dup_rows:
                continue
            if k in seen:
                col.add(idx, F, "SKU repetido", C.SKU,
                        f"El SKU ya aparece en la fila {int(df.at[seen[k], C.ROW_COL])}", "Crítico",
                        df.at[idx, C.SKU], "Asignar SKU único o fusionar variantes")
            else:
                seen[k] = idx

    has_h = ~df["Handle"].map(is_blank)
    # Misma variante (Handle + opciones) repetida
    if all(_has(df, c) for c in C.OPTION_VALUE_COLS):
        opt = df[C.OPTION_VALUE_COLS].apply(lambda s: s.map(norm_key))
        sel = has_h & (opt != "").any(axis=1) & ~df.index.isin(dup_rows)
        key = pd.Series({i: norm_key(df.at[i, "Handle"]) + "|" + "|".join(opt.loc[i]) for i in df.index[sel]}, dtype=object)
        seen = {}
        for idx, k in key.items():
            if k in seen:
                col.add(idx, F, "Variante repetida (Handle + opciones)", "Option1 Value / Option2 Value",
                        f"Mismas opciones que la fila {int(df.at[seen[k], C.ROW_COL])}; Shopify no admite dos variantes iguales",
                        "Crítico", " / ".join(text(df.at[idx, c]) for c in C.OPTION_VALUE_COLS),
                        "Diferenciar el valor de opción (p. ej. agregar L/R o tipo)")
            else:
                seen[k] = idx

    # Imagen repetida dentro del mismo producto
    if _has(df, "Image Src"):
        sel = has_h & ~df["Image Src"].map(is_blank) & ~df.index.isin(dup_rows)
        key = pd.Series({i: norm_key(df.at[i, "Handle"]) + "|" + str(df.at[i, "Image Src"]).strip() for i in df.index[sel]}, dtype=object)
        seen = {}
        for idx, k in key.items():
            if k in seen:
                col.add(idx, F, "Imagen repetida en el producto", "Image Src",
                        f"La misma URL ya está en la fila {int(df.at[seen[k], C.ROW_COL])}", "Advertencia",
                        df.at[idx, "Image Src"], "Quitar la imagen duplicada")
            else:
                seen[k] = idx

    # Mismo Handle con títulos distintos
    if _has(df, "Title"):
        sel = has_h & ~df["Title"].map(is_blank)
        sub = df.loc[sel]
        for h, g in sub.groupby(sub["Handle"].map(norm_key), sort=False):
            titles = g["Title"].map(lambda v: str(v).strip())
            if titles.nunique() > 1:
                main = titles.value_counts().index[0]
                for idx in titles[titles != main].index:
                    col.add(idx, F, "Mismo Handle con títulos distintos", "Title",
                            f"El producto '{h.lower()}' usa mayoritariamente el título '{main}'", "Advertencia",
                            df.at[idx, "Title"], "Unificar el título o separar en otro Handle")


# --------------------------------------------------------------------------- 2. vacíos
def check_empty(df, col: _Collector):
    F = "Campos vacíos"
    first = first_row_mask(df)
    var = variant_mask(df)
    has_h = ~df["Handle"].map(is_blank)
    for c in C.REQUIRED_ALL_ROWS:
        if not _has(df, c):
            continue
        for idx in df.index[df[c].map(is_blank)]:
            col.add(idx, F, f"{c} vacío", c, "Obligatorio en todas las filas (llave del MERGE)" if c == "Handle"
                    else "Obligatorio en todas las filas", "Crítico",
                    sugerencia="Asignar el Handle del producto al que pertenece la fila" if c == "Handle" else "Usar MERGE")
    for c in C.REQUIRED_PRODUCT_FIRST_ROW:
        if _has(df, c):
            for idx in df.index[first & df[c].map(is_blank)]:
                col.add(idx, F, "Dato de producto vacío", c, "Obligatorio en la primera fila del producto",
                        "Crítico", sugerencia="Capturar el dato")
    for c, sev in C.SOFT_PRODUCT_FIELDS:
        if _has(df, c):
            for idx in df.index[first & df[c].map(is_blank)]:
                col.add(idx, F, "Dato de producto vacío", c, "Recomendado en la primera fila del producto",
                        sev, sugerencia="Capturar el dato")
    for c in C.REQUIRED_VARIANT:
        if _has(df, c):
            for idx in df.index[has_h & var & df[c].map(is_blank)]:
                col.add(idx, F, "Dato de variante vacío", c, "Obligatorio en filas de variante", "Crítico",
                        sugerencia="Capturar el dato")
    for c, sev in C.SOFT_VARIANT_FIELDS:
        if _has(df, c):
            for idx in df.index[has_h & var & df[c].map(is_blank)]:
                col.add(idx, F, "Dato de variante vacío", c, "Recomendado para envío", sev,
                        sugerencia="Capturar el peso en kg")


# --------------------------------------------------------------------------- 3. precios
def check_prices(df, col: _Collector, params: PriceParams, vendor_factors: dict | None = None):
    F = "Precios"
    if not _has(df, C.PRICE):
        return
    var = variant_mask(df)
    tol = params.tol_pct / 100
    # factor habitual por Vendor = mediana precio/costo
    facs = {}
    for idx in df.index[var]:
        p, tp = parse_number(df.at[idx, C.PRICE])
        c, tc = parse_number(df.at[idx, C.COST]) if _has(df, C.COST) else (None, "vacio")
        if p and c and c > 0:
            facs[idx] = p / c
    fac_s = pd.Series(facs, dtype=float)
    vend = df["Vendor"].map(norm_key) if _has(df, "Vendor") else pd.Series("", index=df.index)
    habitual = fac_s.groupby(vend.reindex(fac_s.index)).median().to_dict() if len(fac_s) else {}

    for c_name, label in [(C.PRICE, "precio"), (C.COST, "costo")]:
        if not _has(df, c_name):
            continue
        for idx in df.index[var]:
            v = df.at[idx, c_name]
            num, kind = parse_number(v)
            if kind == "vacio":
                continue  # lo reporta "Campos vacíos"
            if kind == "no_num":
                col.add(idx, F, f"{label.capitalize()} no numérico", c_name, "No se puede interpretar como número",
                        "Crítico", v, "Capturar un número sin texto")
                continue
            if kind == "texto_num":
                col.add(idx, F, "Número guardado como texto", c_name, "Shopify/Excel lo tratarán como texto",
                        "Advertencia", v, f"Guardar como número: {num:.2f}")
            if num <= 0:
                col.add(idx, F, f"{label.capitalize()} cero o negativo", c_name, f"{label} = {num}", "Crítico", v,
                        "Revisar el valor con el catálogo del proveedor")
            elif more_than_2_decimals(num):
                col.add(idx, F, "Más de 2 decimales", c_name, "La moneda solo admite centavos",
                        "Advertencia" if c_name == C.PRICE else "Info", v, f"Redondear a {round(num, 2):.2f}")

    for idx, f in fac_s.items():
        p = parse_number(df.at[idx, C.PRICE])[0]
        c = parse_number(df.at[idx, C.COST])[0]
        if p <= c:
            col.add(idx, F, "Precio menor o igual al costo", C.PRICE,
                    f"precio {p:,.2f} ≤ costo {c:,.2f} (margen nulo o negativo; ¿costo en MXN o precio sin convertir?)",
                    "Crítico", df.at[idx, C.PRICE],
                    f"Precio esperado ≈ {round(c * expected_factor(params, vend[idx], vendor_factors)[0], 2):,.2f}")
            continue
        exp, origin = expected_factor(params, vend[idx], vendor_factors)
        if abs(f / exp - 1) > tol:
            col.add(idx, F, "Factor distinto al esperado", C.PRICE,
                    f"precio/costo = {f:.3f}; esperado {exp:.3f} ({origin}) ±{params.tol_pct:g}%",
                    "Info", df.at[idx, C.PRICE], f"Con la fórmula: {round(c * exp, 2):,.2f}")
        hab = habitual.get(vend[idx])
        if hab and abs(f / hab - 1) > tol:
            col.add(idx, F, "Factor fuera del habitual del Vendor", C.PRICE,
                    f"precio/costo = {f:.3f}; habitual de {vend[idx]} = {hab:.3f}",
                    "Advertencia", df.at[idx, C.PRICE], f"Con el factor habitual: {round(c * hab, 2):,.2f}")


# --------------------------------------------------------------------------- 4. formato
def _enum_check(df, col, campo, allowed, standard, F, extra_info=None):
    if not _has(df, campo):
        return
    for idx, v in df[campo].items():
        if is_blank(v):
            continue
        raw = str(v)
        k = norm_key(v)
        if k not in allowed:
            col.add(idx, F, f"{campo} fuera del estándar", campo, f"Valores válidos: {', '.join(sorted(allowed))}",
                    "Crítico", v, standard or "")
        elif raw != k:
            col.add(idx, F, f"{campo} con formato inconsistente", campo, "Debe ir en MAYÚSCULAS sin espacios",
                    "Advertencia", v, k)
        if extra_info and k in allowed and k != standard and k in extra_info:
            col.add(idx, F, f"{campo} distinto al estándar del archivo", campo, extra_info[k], "Info", v, standard)


def check_format(df, col: _Collector, refs: dict):
    F = "Formato"
    _enum_check(df, col, "Status", C.STATUS_ALLOWED, None, F)
    _enum_check(df, col, "Published Scope", C.SCOPE_ALLOWED, C.SCOPE_STANDARD, F,
                {"WEB": "El resto del archivo publica en GLOBAL (tienda y POS)"})
    _enum_check(df, col, "Command", C.COMMAND_ALLOWED, C.COMMAND_STANDARD, F,
                {k: "El archivo trabaja con MERGE (Handle como llave)" for k in C.COMMAND_ALLOWED})

    canon = canonical_option_names(df)
    for c in C.OPTION_NAME_COLS:
        if not _has(df, c):
            continue
        for idx, v in df[c].items():
            if is_blank(v):
                continue
            want = canon.get(option_key(v))
            if want and str(v).strip() != want:
                col.add(idx, F, "Nombre de opción inconsistente", c, f"Forma más frecuente en el archivo: {want}",
                        "Advertencia", v, want)

    units = set(refs.get("unidades") or C.FALLBACK_UNITS)
    if _has(df, "Unidad de medida"):
        for idx, v in df["Unidad de medida"].items():
            if is_blank(v):
                continue
            k = norm_key(v)
            if k not in units:
                col.add(idx, F, "Unidad no autorizada", "Unidad de medida", "No está en la hoja 'Unidades de medida'",
                        "Crítico", v, C.UNIT_MAP.get(k, "Elegir una unidad de la lista"))
            elif str(v) != k:
                col.add(idx, F, "Unidad con formato inconsistente", "Unidad de medida", "Debe ir en MAYÚSCULAS",
                        "Advertencia", v, k)

    if _has(df, "Image Src"):
        for idx, v in df["Image Src"].items():
            if is_blank(v):
                continue
            s = str(v).strip()
            if not URL_RE.match(s):
                col.add(idx, F, "URL de imagen inválida", "Image Src", "Debe iniciar con http(s):// y no tener espacios",
                        "Crítico", v, "Corregir la URL")
            elif not IMG_EXT_RE.search(s):
                col.add(idx, F, "URL sin extensión de imagen", "Image Src",
                        "Puede ser una imagen dinámica; verificar que Shopify la descargue", "Info", v, "Revisar")

    if _has(df, "Gid shopify"):
        for idx, v in df["Gid shopify"].items():
            if not is_blank(v) and not GID_RE.match(str(v).strip()):
                col.add(idx, F, "GID inválido", "Gid shopify", "Formato esperado gid://shopify/TaxonomyCategory/xx-n-n",
                        "Crítico", v, "Tomar el GID de la hoja 'Categorias'")

    if _has(df, C.WEIGHT):
        for idx, v in df[C.WEIGHT].items():
            num, kind = parse_number(v)
            if kind == "no_num":
                col.add(idx, F, "Peso no numérico", C.WEIGHT, "Debe ser un número en kg", "Advertencia", v, "Capturar en kg")
            elif kind == "texto_num":
                col.add(idx, F, "Número guardado como texto", C.WEIGHT, "Peso como texto", "Info", v, f"{num:.2f}")
            elif kind == "num" and num < 0:
                col.add(idx, F, "Peso negativo", C.WEIGHT, "El peso no puede ser negativo", "Advertencia", v, "Revisar")
            elif kind == "num" and more_than_2_decimals(num):
                col.add(idx, F, "Más de 2 decimales", C.WEIGHT, "Se estandariza a 2 decimales", "Info", v, f"{round(num, 2):.2f}")

    if _has(df, "Body HTML"):
        for idx, v in df["Body HTML"].items():
            if not is_blank(v) and not HTML_RE.search(str(v)):
                col.add(idx, F, "Body HTML sin etiquetas", "Body HTML", "La descripción no es HTML",
                        "Advertencia", str(v)[:80], "Envolver en <p>…</p>")

    # Espacios sobrantes (inicio/fin, dobles o espacio duro)
    skip = {C.ROW_COL, "Body HTML"}
    for c in df.columns:
        if c in skip:
            continue
        for idx, v in df[c].items():
            if isinstance(v, str) and v.strip() and (v != v.strip() or "  " in v or "\xa0" in v):
                col.add(idx, F, "Espacios sobrantes", c, "Espacios al inicio/fin, dobles o espacio duro",
                        "Info", repr(v), " ".join(v.replace("\xa0", " ").split()))

    # Handle con mayúsculas/símbolos: se reporta una vez por producto (primera fila)
    first = first_row_mask(df)
    counts = df["Handle"].map(lambda v: norm_key(v) if not is_blank(v) else None).value_counts()
    for idx in df.index[first]:
        h = str(df.at[idx, "Handle"])
        if not HANDLE_RE.match(h):
            motivos = []
            if re.search(r"[A-Z]", h): motivos.append("mayúsculas")
            if " " in h: motivos.append("espacios")
            if re.search(r"[^A-Za-z0-9\- ]", h): motivos.append("símbolos")
            col.add(idx, F, "Handle con mayúsculas o símbolos", "Handle",
                    f"{', '.join(motivos)}; afecta {counts.get(norm_key(h), 1)} filas. Cambiarlo en un producto existente crea un duplicado en Shopify",
                    "Advertencia", h, slugify(h))

    # Vendor/Tipo/Subtipos fuera de mayúsculas (estándar de la plantilla)
    for c in ["Vendor", "Tipo", "Subtipo 1", "Subtipo 2"]:
        if _has(df, c):
            for idx, v in df[c].items():
                if not is_blank(v) and str(v).strip() != str(v).strip().upper():
                    col.add(idx, F, "Texto fuera de MAYÚSCULAS", c, "La plantilla usa MAYÚSCULAS", "Info", v, str(v).strip().upper())


# --------------------------------------------------------------------------- 5. catálogo
def check_catalog(df, col: _Collector, refs: dict):
    F = "Catálogo/jerarquía"
    tipos = refs.get("tipos")
    if tipos is not None and _has(df, "Tipo"):
        t = tipos.map(norm_key)
        triples = set(zip(t["Tipo"], t["Subtipo 1"], t["Subtipo 2"]))
        pairs = {}
        for a, b, c in triples:
            pairs.setdefault((a, b), []).append(c)
        tipos_ok = set(t["Tipo"])
        for idx in df.index[~df["Tipo"].map(is_blank)]:
            a, b, c = (norm_key(df.at[idx, k]) if _has(df, k) else "" for k in ["Tipo", "Subtipo 1", "Subtipo 2"])
            val = f"{a} › {b} › {c}".rstrip(" ›")
            if a not in tipos_ok:
                col.add(idx, F, "Tipo inexistente", "Tipo", "No está en la hoja 'Tipos'", "Crítico", val,
                        f"Usar: {', '.join(sorted(tipos_ok))}")
            elif (a, b) not in pairs:
                op = sorted({y for (x, y) in pairs if x == a})
                col.add(idx, F, "Subtipo 1 no corresponde al Tipo", "Subtipo 1", "Combinación inexistente en 'Tipos'",
                        "Crítico", val, "Opciones: " + ", ".join(op[:6]) + ("…" if len(op) > 6 else ""))
            elif (a, b, c) not in triples:
                op = sorted(x for x in pairs[(a, b)] if x)
                sev = "Advertencia" if c == "" else "Crítico"
                det = "Subtipo 2 vacío" if c == "" else "Subtipo 2 no existe para ese Tipo › Subtipo 1"
                col.add(idx, F, "Combinación Tipo › Subtipo inexistente", "Subtipo 2", det, sev, val,
                        "Opciones: " + ", ".join(op[:6]) + ("…" if len(op) > 6 else ""))

    cats = refs.get("categorias")
    if cats is not None and _has(df, "Categoria"):
        ck = lambda v: norm_key(v)
        ref = {}
        for _, r in cats.iterrows():
            ref[(ck(r["Categoria"]), ck(r["Subcategoria 1"]), ck(r["Subcategoria 2"]))] = text(r["GID"]).strip()
        gid_to_path = {g: k for k, g in ref.items()}
        for idx in df.index[~df["Categoria"].map(is_blank)]:
            key = tuple(ck(df.at[idx, k]) if _has(df, k) else "" for k in ["Categoria", "Subcategoria 1", "Subcategoria 2"])
            val = " › ".join(x for x in (text(df.at[idx, k]) for k in ["Categoria", "Subcategoria 1", "Subcategoria 2"] if _has(df, k)) if x)
            gid = text(df.at[idx, "Gid shopify"]).strip() if _has(df, "Gid shopify") else ""
            if key not in ref:
                col.add(idx, F, "Categoría inexistente", "Categoria", "La ruta no existe en la hoja 'Categorias'",
                        "Crítico", val, "Elegir una ruta válida de 'Categorias'")
                continue
            want = ref[key]
            if gid == want:
                continue
            if gid == "":
                col.add(idx, F, "GID vacío", "Gid shopify", f"La categoría tiene GID {want}", "Advertencia", "", want)
            elif want.startswith(gid + "-"):
                col.add(idx, F, "GID de nivel superior", "Gid shopify",
                        f"El GID apunta a la categoría padre; la ruta completa ({val}) corresponde a otro GID",
                        "Advertencia", gid, want)
            else:
                otro = " › ".join(x.title() for x in gid_to_path.get(gid, ()) if x) or "GID desconocido"
                col.add(idx, F, "GID no corresponde a la categoría", "Gid shopify",
                        f"El GID pertenece a: {otro}", "Crítico", gid, want)


# --------------------------------------------------------------------------- orquestador
def validate(df: pd.DataFrame, refs: dict, params: PriceParams | None = None,
             vendor_factors: dict | None = None, families=None) -> pd.DataFrame:
    params = params or PriceParams()
    families = families or C.FAMILIES
    df = df.copy()
    if "Handle" not in df.columns:
        df["Handle"] = None
    col = _Collector(df)
    if "Duplicados" in families: check_duplicates(df, col)
    if "Campos vacíos" in families: check_empty(df, col)
    if "Precios" in families: check_prices(df, col, params, vendor_factors)
    if "Formato" in families: check_format(df, col, refs)
    if "Catálogo/jerarquía" in families: check_catalog(df, col, refs)
    out = pd.DataFrame(col.rows, columns=ISSUE_COLUMNS)
    sev_order = {s: i for i, s in enumerate(C.SEVERITIES)}
    if len(out):
        out = out.assign(_s=out["severidad"].map(sev_order)).sort_values(["_s", "fila_excel"]).drop(columns="_s")
    return out.reset_index(drop=True)


def summarize(issues: pd.DataFrame, df: pd.DataFrame) -> dict:
    n = len(df)
    rows_bad = issues["fila_excel"].nunique() if len(issues) else 0
    crit_rows = issues.loc[issues["severidad"] == "Crítico", "fila_excel"].nunique() if len(issues) else 0
    handles = df["Handle"].map(lambda v: norm_key(v) if not is_blank(v) else None)
    return {
        "filas": n,
        "productos": int(handles.dropna().nunique()),
        "variantes": int(variant_mask(df).sum()),
        "criticas": int((issues["severidad"] == "Crítico").sum()) if len(issues) else 0,
        "advertencias": int((issues["severidad"] == "Advertencia").sum()) if len(issues) else 0,
        "info": int((issues["severidad"] == "Info").sum()) if len(issues) else 0,
        "filas_con_incidencias": int(rows_bad),
        "filas_con_criticas": int(crit_rows),
        "pct_filas_sin_problemas": round(100 * (n - rows_bad) / n, 1) if n else 0.0,
        "pct_filas_sin_criticas": round(100 * (n - crit_rows) / n, 1) if n else 0.0,
    }

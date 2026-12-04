"""Conversión de catálogos de proveedor (p. ej. FYNE) al formato de la plantilla Shopify,
y conciliación (cruce de tablas) contra la plantilla existente por SKU."""
from __future__ import annotations
import re
from collections import Counter
import pandas as pd

from . import config as C
from .pricing import PriceParams
from .utils import is_blank, norm_key, parse_number, slugify, text

MAPPABLE = [C.SKU, "Title", "Unidad de medida", "Vendor", "_grupo", "_moneda", C.COST, "_publico"]
LABELS = {"_grupo": "Grupo de artículos (auxiliar)", "_moneda": "Moneda (auxiliar)",
          "_publico": "Precio público proveedor (auxiliar)"}


def suggest_mapping(columns) -> dict:
    """{campo_plantilla: columna_proveedor | None} por sinónimos (sin acentos ni mayúsculas)."""
    cols = {norm_key(c): c for c in columns if c != C.ROW_COL}
    out, used = {}, set()
    for field in MAPPABLE:
        out[field] = None
        for syn in C.SUPPLIER_SYNONYMS.get(field, []):
            hit = cols.get(norm_key(syn))
            if hit and hit not in used:
                out[field] = hit
                used.add(hit)
                break
    return out


def map_unit(unit, title) -> tuple[str | None, str]:
    """PZA→PIEZA; si el título indica par ("Pair", "Sold in Pairs") → PAR. Devuelve (unidad, motivo)."""
    t = text(title).lower()
    if any(re.search(p, t) for p in C.PAIR_PATTERNS):
        return "PAR", "título indica par"
    k = norm_key(unit)
    if not k:
        return None, "sin unidad"
    return C.UNIT_MAP.get(k, k), ("sinónimo" if k in C.UNIT_MAP else "igual")


def convert(sup: pd.DataFrame, mapping: dict, params: PriceParams, template: pd.DataFrame | None = None,
            use_existing_handles: bool = True):
    """Convierte el catálogo a las 37 columnas de la plantilla.

    Devuelve (df_plantilla, incidencias_proveedor, notas). Conserva _fila del catálogo."""
    get = lambda r, f: r.get(mapping.get(f)) if mapping.get(f) else None
    sku_to_handle = {}
    if template is not None and use_existing_handles and C.SKU in template.columns:
        for _, r in template.iterrows():
            if not is_blank(r[C.SKU]) and not is_blank(r["Handle"]):
                sku_to_handle.setdefault(norm_key(r[C.SKU]), text(r["Handle"]))
    rows, issues = [], []
    groups = Counter(norm_key(get(r, "_grupo")) for _, r in sup.iterrows() if mapping.get("_grupo"))

    def issue(r, regla, campo, detalle, sev, valor, sug, fam="Catálogo/jerarquía"):
        issues.append({"fila_excel": int(r[C.ROW_COL]), "handle": "", "sku": text(get(r, C.SKU)), "familia": fam,
                       "regla": regla, "campo": campo, "detalle": detalle, "severidad": sev,
                       "valor_actual": text(valor), "sugerencia": sug})

    for _, r in sup.iterrows():
        title, sku = text(get(r, "Title")).strip(), text(get(r, C.SKU)).strip()
        if not title and not sku:
            continue
        unit, why = map_unit(get(r, "Unidad de medida"), title)
        cost, ck = parse_number(get(r, C.COST))
        mon = norm_key(get(r, "_moneda")) if mapping.get("_moneda") else "USD"
        price = round(cost * params.multiplier, 2) if cost is not None and cost > 0 and mon == "USD" else None
        existing = sku_to_handle.get(norm_key(sku))
        row = {c: None for c in C.TEMPLATE_COLUMNS}
        row.update({C.ROW_COL: r[C.ROW_COL], "Handle": existing or (slugify(title) or None), "Command": "MERGE",
                    "Title": title or None, "Unidad de medida": unit,
                    "Vendor": norm_key(get(r, "Vendor")) or None, C.SKU: sku or None,
                    C.COST: cost if cost is not None else get(r, C.COST), C.PRICE: price,
                    "Variant Command": "MERGE"})
        rows.append(row)
        if mapping.get("_moneda") and mon != "USD":
            issue(r, "Moneda distinta de USD", "Moneda", "La fórmula asume costo en USD; no se calculó precio",
                  "Crítico", get(r, "_moneda"), "Convertir el costo a USD", "Precios")
        g = norm_key(get(r, "_grupo")) if mapping.get("_grupo") else ""
        if g and (g in C.GENERIC_GROUPS or (groups[g] == 1 and len(groups) > 1)):
            main = groups.most_common(1)[0][0]
            issue(r, "Grupo de artículos atípico", "GrupoArticulos",
                  f"Grupo genérico o único en el catálogo (el más común es '{main.title()}')", "Advertencia",
                  get(r, "_grupo"), f"Revisar; probablemente '{main.title()}'")
        if why == "título indica par" and norm_key(get(r, "Unidad de medida")) not in ("", "PAR"):
            issue(r, "Unidad del proveedor contradice el título", "UnidadCompra",
                  f"El catálogo dice {text(get(r, 'Unidad de medida'))} pero el título indica par; se usa PAR",
                  "Info", get(r, "Unidad de medida"), "PAR", "Formato")
        if mapping.get("_publico"):
            pub, _ = parse_number(get(r, "_publico"))
            if pub is not None and cost and pub <= cost:
                issue(r, "Precio público ≤ costo del proveedor", "PÚBLICO", f"público {pub} ≤ costo {cost}",
                      "Advertencia", get(r, "_publico"), "Revisar el catálogo", "Precios")
    out = pd.DataFrame(rows, columns=[C.ROW_COL] + C.TEMPLATE_COLUMNS)
    notes = {"handles_existentes": sum(1 for r in rows if sku_to_handle.get(norm_key(r[C.SKU]))),
             "handles_nuevos": sum(1 for r in rows if not sku_to_handle.get(norm_key(r[C.SKU])))}
    cols = ["fila_excel", "handle", "sku", "familia", "regla", "campo", "detalle", "severidad", "valor_actual", "sugerencia"]
    return out, pd.DataFrame(issues, columns=cols), notes


def pending_fields(converted: pd.DataFrame) -> pd.DataFrame:
    """Campos de la plantilla que el catálogo no trae: lista de pendientes por capturar."""
    req = C.REQUIRED_ALL_ROWS + C.REQUIRED_PRODUCT_FIRST_ROW + C.REQUIRED_VARIANT + ["Body HTML", "Image Src", C.WEIGHT, "Gid shopify"]
    n = len(converted)
    recs = [{"campo": c, "filas_vacias": int(converted[c].map(is_blank).sum()), "de": n} for c in req]
    return pd.DataFrame(recs).query("filas_vacias > 0").sort_values("filas_vacias", ascending=False).reset_index(drop=True)


def reconcile(converted: pd.DataFrame, template: pd.DataFrame, params: PriceParams) -> pd.DataFrame:
    """Cruce por SKU: ¿existe?, ¿coincide el costo?, precio plantilla vs calculado, título y unidad."""
    t = template[~template[C.SKU].map(is_blank)].copy()
    t["_k"] = t[C.SKU].map(norm_key)
    t = t.drop_duplicates("_k").set_index("_k")
    recs = []
    for _, r in converted.iterrows():
        k = norm_key(r[C.SKU])
        e = t.loc[k] if k in t.index else None
        cost = parse_number(r[C.COST])[0]
        rec = {"fila_catalogo": r[C.ROW_COL], "sku": r[C.SKU], "existe_en_plantilla": e is not None,
               "fila_plantilla": None, "costo_catalogo": cost, "costo_plantilla": None, "costo_coincide": None,
               "precio_plantilla": None, "precio_calculado": r[C.PRICE], "dif_precio_%": None,
               "titulo_igual": None, "titulo_plantilla": None, "unidad_catalogo": r["Unidad de medida"],
               "unidad_plantilla": None}
        if e is not None:
            cp, pp = parse_number(e[C.COST])[0], parse_number(e[C.PRICE])[0]
            rec.update({"fila_plantilla": int(e[C.ROW_COL]), "costo_plantilla": cp,
                        "costo_coincide": cp is not None and cost is not None and abs(cp - cost) < 0.005,
                        "precio_plantilla": pp,
                        "dif_precio_%": round(100 * (r[C.PRICE] / pp - 1), 4) if pp and r[C.PRICE] else None,
                        "titulo_igual": norm_key(e["Title"]) == norm_key(r["Title"]),
                        "titulo_plantilla": text(e["Title"]), "unidad_plantilla": text(e["Unidad de medida"])})
        recs.append(rec)
    return pd.DataFrame(recs)


PRODUCT_FIELDS = ["Body HTML", "Tipo", "Subtipo 1", "Subtipo 2", "Categoria", "Subcategoria 1",
                  "Subcategoria 2", "Ficha técnica", "Status", "Published Scope", "Gid shopify"]
VARIANT_FIELDS = [C.WEIGHT, "Option1 Name", "Option1 Value", "Option2 Name", "Option2 Value"]


def enrich_from_template(converted: pd.DataFrame, template: pd.DataFrame):
    """Cruce de tablas: para SKUs que ya existen, completa los campos VACÍOS con los de la
    plantilla (datos de producto desde la primera fila del Handle; de variante desde la fila
    del SKU). Nunca sobrescribe lo que trae el catálogo. Devuelve (df, bitácora)."""
    df = converted.copy()
    log = []
    first = {}
    for _, r in template.iterrows():
        h = norm_key(r["Handle"])
        if h and h not in first:
            first[h] = r
    by_sku = {}
    for _, r in template.iterrows():
        if not is_blank(r[C.SKU]):
            by_sku.setdefault(norm_key(r[C.SKU]), r)
    for idx, r in df.iterrows():
        v = by_sku.get(norm_key(r[C.SKU]))
        if v is None:
            continue
        p = first.get(norm_key(r["Handle"]))
        for fields, src in ((PRODUCT_FIELDS, p), (VARIANT_FIELDS, v)):
            if src is None:
                continue
            for f in fields:
                if is_blank(df.at[idx, f]) and not is_blank(src.get(f)):
                    df.at[idx, f] = src[f]
                    log.append({"fila_excel": int(r[C.ROW_COL]), "handle": text(r["Handle"]), "campo": f,
                                "regla": "Completar desde plantilla (SKU existente)", "antes": "",
                                "despues": text(src[f])[:120]})
    return df, pd.DataFrame(log, columns=["fila_excel", "handle", "campo", "regla", "antes", "despues"])

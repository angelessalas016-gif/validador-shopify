"""Validador de cargas masivas Shopify — interfaz Streamlit.

Ejecutar:  streamlit run app.py
Toda la lógica vive en core/ (sin streamlit); este archivo solo arma la interfaz.
"""
from __future__ import annotations
import os
import pandas as pd
import streamlit as st

from core import charts, config as C
from core.loader import load
from core.pdf_extract import HAS_PDF
from core.pipeline import run_supplier, run_template
from core.pricing import PriceParams, factor_by_vendor, preview
from core.report import build_excel, export_frame, summary_table, time_savings, to_csv_bytes
from core.supplier import LABELS, MAPPABLE, suggest_mapping
from core.utils import norm_key

HERE = os.path.dirname(os.path.abspath(__file__))
LOCAL_TEMPLATE = os.path.join(HERE, "data", "Productos Rocketerías.xlsx")

st.set_page_config(page_title="Validador de cargas Shopify", page_icon="🔎", layout="wide")


@st.cache_data(show_spinner="Leyendo archivo con pandas…")
def cached_load(raw: bytes | str, name: str, ref_raw: bytes | str | None):
    return load(raw, name, ref_src=ref_raw)


@st.cache_data(show_spinner=False)
def fetch_template(src: str):
    """Lee la plantilla de referencia (local si existe; si no, desde GitHub)."""
    return load(src, os.path.basename(src)).data


def source_bytes(path_or_url: str) -> bytes | str:
    return open(path_or_url, "rb").read() if os.path.exists(path_or_url) else path_or_url


# ============================================================================ barra lateral
sb = st.sidebar
sb.header("1 · Archivo")
mode = sb.radio("Origen", ["Base de ejemplo (GitHub)", "Subir archivo"], horizontal=False)
types = ["xlsx", "csv"] + (["pdf"] if HAS_PDF else [])
ref_default = LOCAL_TEMPLATE if os.path.exists(LOCAL_TEMPLATE) else C.GITHUB_DATA_URL
if mode == "Subir archivo":
    up = sb.file_uploader("Plantilla Shopify o catálogo de proveedor", type=types,
                          help="Excel (.xlsx) o CSV; PDF solo si pdfplumber está instalado.")
    if up is None:
        st.title("Validador de cargas masivas para Shopify")
        st.info("Sube un archivo en la barra lateral o elige la base de ejemplo.")
        st.stop()
    raw, name = up.getvalue(), up.name
else:
    url = sb.text_input("Enlace", C.GITHUB_DATA_URL)
    use_local = os.path.exists(LOCAL_TEMPLATE) and url == C.GITHUB_DATA_URL
    raw, name = (source_bytes(LOCAL_TEMPLATE) if use_local else url), "Productos Rocketerías.xlsx"

sb.header("2 · Precio (supuestos)")
tc = sb.number_input("Tipo de cambio USD→MXN", min_value=0.01, value=C.DEFAULT_TC, step=0.01, format="%.4f",
                     help="SUPUESTO. El Excel solo identifica TC × factor (= 39.408 para FYNE).")
factor = sb.number_input("Factor (multiplicador de margen)", min_value=0.01, value=C.DEFAULT_FACTOR, step=0.05, format="%.4f")
iva = sb.number_input("IVA (%)", min_value=0.0, max_value=100.0, value=C.DEFAULT_IVA_PCT, step=1.0)
tol = sb.number_input("Tolerancia del factor (±%)", min_value=0.1, max_value=50.0, value=C.DEFAULT_TOLERANCE_PCT, step=0.5)
params = PriceParams(tc, factor, iva, tol)
recalc = sb.checkbox("Recalcular precios de la plantilla", value=False,
                     help="Sobrescribe variant price = costo × TC × factor × (1+IVA). El precio original queda en la bitácora.")
with sb.expander("Factor esperado por Vendor (opcional)"):
    st.caption("Si un Vendor tiene su propio factor efectivo (precio/costo), captúralo aquí; si no, se usa la fórmula global.")
    vf_df = st.data_editor(pd.DataFrame({"Vendor": pd.Series(dtype=str), "factor_efectivo": pd.Series(dtype=float)}),
                           num_rows="dynamic", width="stretch", key="vf")
vendor_factors = {norm_key(r.Vendor): float(r.factor_efectivo) for r in vf_df.itertuples()
                  if isinstance(r.Vendor, str) and r.Vendor.strip() and pd.notna(r.factor_efectivo) and r.factor_efectivo > 0}

sb.header("3 · Estandarización")
opts = {
    "trim": sb.checkbox("Quitar espacios sobrantes", True),
    "upper": sb.checkbox("MAYÚSCULAS en Status, Scope, Command, Vendor, Unidad, Tipo y Subtipos", True),
    "options": sb.checkbox("Unificar nombres de opción (forma más frecuente)", True),
    "numbers": sb.checkbox("Precio, costo y peso a 2 decimales", True),
    "typos": sb.checkbox("Corregir typos conocidos", True),
    "dashes": sb.checkbox("Unificar guiones en el título", True),
    "handle": sb.checkbox("Normalizar Handle", False,
                          help="⚠️ Cambiar el Handle de un producto existente crea un producto DUPLICADO en Shopify."),
}
if opts["handle"]:
    sb.warning("Normalizar el Handle crea productos nuevos para los que ya existen en Shopify.")
with sb.expander("Diccionario de typos (editable)"):
    typo_df = st.data_editor(pd.DataFrame(list(C.DEFAULT_TYPOS.items()), columns=["incorrecto", "correcto"]),
                             num_rows="dynamic", width="stretch", key="typos")
typos = {str(a): str(b) for a, b in typo_df.itertuples(index=False) if isinstance(a, str) and a}

sb.header("4 · Ahorro de tiempo")
secs_row = sb.number_input("Segundos de revisión manual por fila (SUPUESTO)", min_value=1, value=C.DEFAULT_SECONDS_PER_ROW, step=5)

# ============================================================================ carga
try:
    lr = cached_load(raw, name, source_bytes(ref_default))
except Exception as e:  # archivo ilegible: avisar, no romper
    st.error(f"No se pudo leer el archivo: {e}")
    st.stop()

st.title("Validador de cargas masivas para Shopify")
st.caption(f"**{name}** · hoja «{lr.sheet}» · detectado como **{lr.kind}** "
           f"(coincidencia plantilla {lr.score_template:.0%}, proveedor {lr.score_supplier:.0%})")
for w in lr.warnings:
    st.warning(w)
if lr.kind == "desconocido":
    st.error("El archivo no se parece a la plantilla ni a un catálogo de proveedor. Revisa las columnas.")
    st.dataframe(lr.data.head(20), width="stretch")
    st.stop()

# ============================================================================ proceso
if lr.kind == "plantilla":
    res = run_template(lr, params, opts, typos, recalc, vendor_factors)
else:
    st.subheader("Mapeo de columnas del proveedor")
    st.caption("Sugerido por sinónimos; corrígelo si hace falta. Los campos auxiliares no se exportan.")
    sugg = suggest_mapping(lr.data.columns)
    cols = ["(ninguna)"] + [c for c in lr.data.columns if c != C.ROW_COL]
    mapping, grid = {}, st.columns(4)
    for i, f in enumerate(MAPPABLE):
        cur = sugg.get(f) or "(ninguna)"
        sel = grid[i % 4].selectbox(LABELS.get(f, f), cols, index=cols.index(cur), key=f"map_{f}")
        mapping[f] = None if sel == "(ninguna)" else sel
    if not mapping.get(C.SKU) or not mapping.get("Title") or not mapping.get(C.COST):
        st.error("Mapea al menos SKU, Título y Costo para continuar.")
        st.stop()
    c1, c2 = st.columns(2)
    use_existing = c1.checkbox("Usar el Handle existente si el SKU ya está en la plantilla", True,
                               help="Evita crear duplicados: con MERGE el Handle es la llave.")
    enrich = c2.checkbox("Completar campos vacíos desde la plantilla (SKU existente)", True)
    try:
        template_df = fetch_template(ref_default)
    except Exception as e:
        st.warning(f"No se pudo leer la plantilla de referencia ({e}); se convierte sin conciliación.")
        template_df = None
    res = run_supplier(lr, params, mapping, template_df, opts, typos, use_existing, enrich, vendor_factors)

sb_, sa = res.summary_before, res.summary_after
sav = time_savings(sa["filas"], secs_row, res.seconds)

# ============================================================================ KPIs
k = st.columns(6)
k[0].metric("Filas", f"{sa['filas']:,}")
k[1].metric("Productos / variantes", f"{sa['productos']:,} / {sa['variantes']:,}")
k[2].metric("Críticas", f"{sa['criticas']:,}", delta=f"{sa['criticas'] - sb_['criticas']:+,}", delta_color="inverse")
k[3].metric("Advertencias", f"{sa['advertencias']:,}", delta=f"{sa['advertencias'] - sb_['advertencias']:+,}", delta_color="inverse")
k[4].metric("% filas sin problemas", f"{sa['pct_filas_sin_problemas']}%",
            delta=f"{sa['pct_filas_sin_problemas'] - sb_['pct_filas_sin_problemas']:+.1f} pts",
            help=f"Sin incidencias críticas: {sa['pct_filas_sin_criticas']}%")
k[5].metric("Ahorro estimado", f"{sav['ahorro_horas']:.1f} h",
            help=f"Manual (supuesto {secs_row}s/fila): {sav['manual_horas']} h · automático (medido): {sav['auto_segundos']} s")

# ============================================================================ pestañas
names = ["Resumen", "Precios", "Incidencias", "Estandarización", "Datos", "Descargas"]
if lr.kind == "proveedor":
    names.insert(1, "Proveedor")
tabs = dict(zip(names, st.tabs(names)))

with tabs["Resumen"]:
    a, b = st.columns(2)
    a.pyplot(charts.issues_by_rule(res.issues_after), width="stretch")
    b.pyplot(charts.issues_by_field(res.issues_after), width="stretch")
    a, b = st.columns(2)
    a.pyplot(charts.before_after(res.issues_before, res.issues_after), width="stretch")
    b.pyplot(charts.pct_rows_by_vendor(res.processed, res.issues_after), width="stretch")
    st.pyplot(charts.factor_histogram(res.processed, params.multiplier, params.tol_pct), width="stretch")

with tabs["Precios"]:
    st.markdown(f"**Fórmula con los valores actuales:** `{params.formula()}`")
    st.caption("TC, factor e IVA son supuestos editables. El archivo solo identifica su producto (factor efectivo).")
    st.markdown("**Vista previa (5 filas)**")
    st.dataframe(preview(res.processed, params), width="stretch", hide_index=True)
    st.markdown("**¿La fórmula reproduce los precios existentes?** (factor efectivo por Vendor)")
    fbv = factor_by_vendor(res.original if lr.kind == "plantilla" else res.processed, params)
    st.dataframe(fbv, width="stretch", hide_index=True)
    if len(fbv):
        ok = fbv.loc[fbv["cuadra"], "vendor"].tolist()
        st.info(f"Cuadran con ±{params.tol_pct:g}%: {', '.join(ok) or 'ninguno'}. "
                "Los demás Vendors usan otro factor efectivo; captúralo en «Factor esperado por Vendor» si es su política.")

if "Proveedor" in tabs:
    with tabs["Proveedor"]:
        n = res.extra["notas"]
        st.markdown(f"Handles existentes reutilizados: **{n['handles_existentes']}** · nuevos: **{n['handles_nuevos']}**")
        if "conciliacion" in res.extra:
            rc = res.extra["conciliacion"]
            m = st.columns(4)
            m[0].metric("SKUs en plantilla", f"{int(rc['existe_en_plantilla'].sum())}/{len(rc)}")
            m[1].metric("Costo coincide", f"{int(rc['costo_coincide'].fillna(False).sum())}")
            m[2].metric("Dif. máx. de precio", f"{rc['dif_precio_%'].abs().max():.3f}%" if rc['dif_precio_%'].notna().any() else "—")
            m[3].metric("Título igual", f"{int(rc['titulo_igual'].fillna(False).sum())}")
            st.markdown("**Conciliación por SKU (catálogo vs plantilla)**")
            st.dataframe(rc, width="stretch", hide_index=True)
        st.markdown("**Pendientes por capturar** (campos que el catálogo no trae)")
        st.dataframe(res.extra["pendientes"], width="stretch", hide_index=True)

with tabs["Incidencias"]:
    iss = res.issues_after
    f1, f2, f3 = st.columns([1, 2, 2])
    sev = f1.multiselect("Severidad", C.SEVERITIES, default=C.SEVERITIES)
    reglas = f2.multiselect("Regla", sorted(iss["regla"].unique()) if len(iss) else [])
    q = f3.text_input("Buscar (handle, SKU, valor, detalle)")
    view = iss[iss["severidad"].isin(sev)]
    if reglas:
        view = view[view["regla"].isin(reglas)]
    if q:
        mask = view[["handle", "sku", "valor_actual", "detalle", "campo"]].astype(str).apply(
            lambda s: s.str.contains(q, case=False, regex=False)).any(axis=1)
        view = view[mask]
    st.caption(f"{len(view):,} de {len(iss):,} incidencias (estado después de estandarizar). "
               "Duplicados, vacíos y errores de precio no se corrigen solos.")
    st.dataframe(view, width="stretch", hide_index=True, height=480)

with tabs["Estandarización"]:
    ch = res.changes
    st.caption(f"{len(ch):,} cambios aplicados, cada uno con su valor antes y después.")
    if len(ch):
        st.dataframe(ch.groupby(["regla", "campo"]).size().rename("cambios").reset_index(), width="stretch", hide_index=True)
        st.dataframe(ch, width="stretch", hide_index=True, height=420)

with tabs["Datos"]:
    a, b = st.columns(2)
    a.markdown("**Original**")
    a.dataframe(res.original, width="stretch", height=480, hide_index=True)
    b.markdown("**Estandarizado** (lo que se exporta)")
    b.dataframe(res.processed, width="stretch", height=480, hide_index=True)

with tabs["Descargas"]:
    summ = summary_table(sb_, sa, sav, params, len(res.changes), name, lr.kind)
    extra = {}
    if lr.kind == "proveedor":
        extra["Pendientes"] = res.extra["pendientes"]
        if "conciliacion" in res.extra:
            extra["Conciliación"] = res.extra["conciliacion"]
    xlsx = build_excel(res.processed, summ, res.issues_after, res.changes, extra)
    base = os.path.splitext(name)[0]
    d1, d2, d3 = st.columns(3)
    d1.download_button("⬇️ Excel procesado (4 hojas)", xlsx, f"{base}_procesado.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
    d2.download_button("⬇️ CSV procesado", to_csv_bytes(export_frame(res.processed)), f"{base}_procesado.csv",
                       "text/csv", width="stretch")
    d3.download_button("⬇️ CSV de incidencias", to_csv_bytes(res.issues_after), f"{base}_incidencias.csv",
                       "text/csv", width="stretch")
    st.dataframe(summ.astype(str), width="stretch", hide_index=True)

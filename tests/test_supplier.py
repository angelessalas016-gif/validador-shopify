import pandas as pd
import pytest
from core import config as C
from core.loader import load
from core.pdf_extract import HAS_PDF, pdf_to_dataframe
from core.pipeline import run_supplier
from core.supplier import convert, map_unit, reconcile, suggest_mapping
from conftest import FYNE_PDF, FYNE_XLSX, TEMPLATE


@pytest.fixture(scope="module")
def fyne():
    return load(FYNE_XLSX, ref_src=TEMPLATE)


@pytest.mark.skipif(not HAS_PDF, reason="pdfplumber no instalado")
def test_extraccion_pdf():
    df = pdf_to_dataframe(open(FYNE_PDF, "rb").read())
    assert df.shape == (88, 8)
    assert list(df.columns) == ["SKU", "Articulo", "UnidadCompra", "Fabricante", "GrupoArticulos", "Moneda", "Costo", "PÚBLICO"]
    assert df["UnidadCompra"].value_counts().to_dict() == {"PZA": 83, "KIT": 5}   # KIT en su columna
    assert df.loc[df["SKU"] == "F8000 0230", "UnidadCompra"].iloc[0] == "PZA"      # ")PZA" pegado se separa
    assert df.loc[df["SKU"] == "F8000 0230", "Articulo"].iloc[0].endswith("(Sold in Pairs)")


def test_detecta_proveedor_y_mapeo(fyne):
    assert fyne.kind == "proveedor"
    m = suggest_mapping(fyne.data.columns)
    assert m[C.SKU] == "SKU" and m["Title"] == "Articulo" and m[C.COST] == "Costo"
    assert m["Unidad de medida"] == "UnidadCompra" and m["_publico"] == "PÚBLICO"


def test_unidades():
    assert map_unit("PZA", "Speaker") == ("PIEZA", "sinónimo")
    assert map_unit("PZA", "Stand (Sold in Pairs)")[0] == "PAR"
    assert map_unit("PZA", "F5S Bookshelf (Pair)")[0] == "PAR"
    assert map_unit(None, "Algo")[0] is None


def test_conversion_y_conciliacion(fyne, tpl, params):
    conv, iss, notes = convert(fyne.data, suggest_mapping(fyne.data.columns), params, tpl.data)
    assert list(conv.columns[1:]) == C.TEMPLATE_COLUMNS
    assert notes == {"handles_existentes": 88, "handles_nuevos": 0}
    rec = reconcile(conv, tpl.data, params)
    assert rec["existe_en_plantilla"].all() and rec["costo_coincide"].all()
    assert rec["dif_precio_%"].abs().max() < 0.001                       # costo × 45.71 = precio Shopify
    assert (rec["unidad_catalogo"] == rec["unidad_plantilla"]).sum() == 86
    assert set(iss.loc[iss["regla"] == "Grupo de artículos atípico", "valor_actual"]) == {"Artículos"}


def test_sin_plantilla_handle_es_slug(fyne, params):
    conv, _, notes = convert(fyne.data, suggest_mapping(fyne.data.columns), params, None)
    assert notes["handles_nuevos"] == 88
    assert conv["Handle"].iloc[0] == "f3-10in-driver-subwoofer-black-ash"


def test_moneda_distinta(fyne, params):
    d = fyne.data.head(3).copy(); d["Moneda"] = "MXN"
    conv, iss, _ = convert(d, suggest_mapping(d.columns), params, None)
    assert conv["variant price"].isna().all()
    assert (iss["regla"] == "Moneda distinta de USD").sum() == 3


def test_pipeline_proveedor_pendientes(fyne, tpl, params):
    res = run_supplier(fyne, params, template=tpl.data)
    sin = run_supplier(fyne, params, template=tpl.data, enrich=False)
    assert res.summary_after["criticas"] < sin.summary_after["criticas"]
    assert "Image Src" in set(res.extra["pendientes"]["campo"])
    assert set(sin.extra["pendientes"]["campo"]) >= {"Tipo", "Categoria", "Status"}

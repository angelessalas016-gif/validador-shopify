import io
import pandas as pd
from core import config as C
from core.loader import load, read_csv_any, github_raw
from conftest import TEMPLATE


def test_detecta_plantilla_y_referencias(tpl):
    assert tpl.kind == "plantilla" and tpl.sheet == "Productos Mirna"
    assert tpl.data.shape == (1517, 38)
    assert tpl.data[C.ROW_COL].iloc[0] == 2 and tpl.data[C.ROW_COL].iloc[-1] == 1518
    assert len(tpl.references["tipos"]) == 605 and len(tpl.references["categorias"]) == 1768
    # la hoja de unidades no tiene encabezado: PIEZA debe contarse como unidad
    assert "PIEZA" in tpl.references["unidades"] and len(tpl.references["unidades"]) == 17


def test_csv_codificacion_y_separador(tmp_path, tpl):
    df = pd.read_excel(TEMPLATE, sheet_name="Productos Mirna", dtype=object).head(30)
    for enc, sep in [("cp1252", ";"), ("utf-8-sig", ","), ("latin-1", "\t")]:
        p = tmp_path / f"t_{enc}.csv"
        df.to_csv(p, sep=sep, index=False, encoding=enc, errors="replace")
        r = load(str(p))
        assert r.kind == "plantilla" and len(r.data) == 30
        assert "Ficha técnica" in r.data.columns   # el acento sobrevive


def test_columnas_faltantes_avisa_y_no_rompe(tmp_path):
    df = pd.read_excel(TEMPLATE, sheet_name="Productos Mirna", dtype=object).head(10)
    df = df.drop(columns=["Peso (Kg)", "Gid shopify", "Body HTML"])
    p = tmp_path / "falta.xlsx"; df.to_excel(p, index=False)
    r = load(str(p))
    assert r.kind == "plantilla"
    assert any("Faltan 3 columnas" in w for w in r.warnings)
    assert all(c in r.data.columns for c in C.TEMPLATE_COLUMNS)
    assert any("Tipos" in w for w in r.warnings)          # sin hojas de referencia: avisa


def test_celdas_solo_espacios_son_vacias():
    from core.utils import is_blank
    assert is_blank("   ") and is_blank("\xa0") and is_blank(None) and is_blank(float("nan"))
    assert not is_blank("0") and not is_blank(0)


def test_url_github_a_raw():
    u = "https://github.com/Joseeduardoacgarcia/BASE-DATOS-PROYECTO/blob/main/Productos%20Rocketer%C3%ADas.xlsx"
    assert github_raw(u) == C.GITHUB_DATA_URL

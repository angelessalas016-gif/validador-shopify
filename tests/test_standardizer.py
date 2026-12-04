from core.standardizer import standardize
from core.validators import validate
from core.utils import more_than_2_decimals, parse_number
from conftest import rows


def test_estandarizacion_segura(tpl, params):
    before = tpl.data.copy()
    std, log = standardize(tpl.data)
    assert tpl.data.equals(before)                       # no muta la entrada
    assert std.shape == tpl.data.shape                   # no borra filas (duplicados solo se reportan)
    assert set(std["Status"].dropna()) == {"ACTIVE", "DRAFT"}
    assert set(std["Published Scope"].dropna()) == {"GLOBAL", "WEB"}
    assert set(std["Option1 Name"].dropna()) | set(std["Option2 Name"].dropna()) == {"COLOR", "MEDIDAS", "Voltaje"}
    assert not any(more_than_2_decimals(parse_number(v)[0]) for v in std["variant price"] if parse_number(v)[0] is not None)
    t = std["Title"].dropna()
    assert not t.str.contains("Premiun|isoFlare|Isoflare|–|\\(Pair\\)").any()
    assert std["Handle"].equals(tpl.data["Handle"])      # Handle intacto por defecto


def test_bitacora_antes_despues(tpl):
    _, log = standardize(tpl.data)
    assert list(log.columns) == ["fila_excel", "handle", "campo", "regla", "antes", "despues"]
    r = log[(log["fila_excel"] == 760) & (log["campo"] == "variant cost")]
    assert len(log) == 477
    assert (log["antes"] != log["despues"]).all()


def test_no_corrige_duplicados_ni_precios(tpl, params):
    std, _ = standardize(tpl.data)
    after = validate(std, tpl.references, params)
    assert len(rows(after, "Fila completamente idéntica")) == 115
    assert len(rows(after, "Precio menor o igual al costo")) == 5
    assert len(rows(after, "Handle vacío")) == 140


def test_opciones_desactivables_y_typos_editables(tpl):
    std, log = standardize(tpl.data, {"upper": False, "typos": True}, typos={"Walnut": "Nogal"})
    assert "Draft" in set(std["Status"].dropna())
    assert std["Title"].dropna().str.contains("Nogal").any()
    assert std["Title"].dropna().str.contains("Premiun").any()   # el diccionario reemplaza al default


def test_normalizar_handle_opcional(tpl):
    std, log = standardize(tpl.data, {"handle": True})
    assert "ip-1015hsa-gy" in set(std["Handle"].dropna())
    assert log["regla"].str.contains("Normalizar Handle").any()

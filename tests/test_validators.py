import pandas as pd
from core.validators import validate, summarize
from conftest import rows, mini

# ---------------------------------------------------------------- 1. Duplicados
def test_filas_identicas(issues):
    assert len(rows(issues, "Fila completamente idéntica")) == 115


def test_variante_repetida(issues):
    r = rows(issues, "Variante repetida (Handle + opciones)")
    assert set(r["fila_excel"]) == {776, 837, 1506, 1514}


def test_imagen_repetida_y_titulos(issues):
    assert len(rows(issues, "Imagen repetida en el producto")) == 9
    t = rows(issues, "Mismo Handle con títulos distintos")
    assert "b-station2" in set(t["handle"]) and t["handle"].nunique() == 34


def test_sku_repetido_sintetico(tpl, params):
    d = tpl.data[tpl.data["Variant SKU"].notna()].head(3).copy()
    d.loc[d.index[1], "Variant SKU"] = d.loc[d.index[0], "Variant SKU"] + " "   # espacio no lo esconde
    iss = validate(d, tpl.references, params)
    assert len(rows(iss, "SKU repetido")) == 1


def test_handle_repetido_no_es_duplicado(issues):
    # 530 Handles en 1,517 filas: un Handle repetido por sí solo no genera incidencia de duplicado
    assert len(rows(issues, "SKU repetido")) == 0

# ---------------------------------------------------------------- 2. Vacíos
def test_handle_y_command_vacios(issues):
    assert len(rows(issues, "Handle vacío")) == 140
    assert set(rows(issues, "Command vacío")["fila_excel"]) == {1518}


def test_vacios_producto_y_variante(issues):
    p = rows(issues, "Dato de producto vacío", severidad="Crítico")
    assert p.groupby("campo").size().to_dict() == {"Categoria": 10, "Subtipo 1": 10, "Tipo": 10}
    v = rows(issues, "Dato de variante vacío", severidad="Crítico")
    assert set(zip(v["fila_excel"], v["campo"])) == {(82, "variant price"), (82, "variant cost"),
                                                     (708, "variant cost"), (830, "variant cost")}

# ---------------------------------------------------------------- 3. Precios
def test_precio_igual_costo(issues):
    assert set(rows(issues, "Precio menor o igual al costo")["fila_excel"]) == {712, 717, 719, 720, 722}


def test_mas_de_dos_decimales(issues):
    assert len(rows(issues, "Más de 2 decimales", campo="variant price")) == 241


def test_factor_fuera_del_vendor(issues):
    r = rows(issues, "Factor fuera del habitual del Vendor")
    assert set(r["handle"]) == {"lcr750", "movie-all-in"}


def test_precios_sinteticos(tpl, params):
    d = tpl.data[tpl.data["variant price"].notna()].head(4).copy()
    d["variant price"] = d["variant price"].astype(object)
    d.iloc[0, d.columns.get_loc("variant price")] = "12,345.50"   # número como texto
    d.iloc[1, d.columns.get_loc("variant price")] = "consultar"   # no numérico
    d.iloc[2, d.columns.get_loc("variant price")] = 0             # cero
    iss = validate(d, tpl.references, params)
    assert len(rows(iss, "Número guardado como texto")) == 1
    assert len(rows(iss, "Precio no numérico", severidad="Crítico")) == 1
    assert len(rows(iss, "Precio cero o negativo", severidad="Crítico")) == 1


def test_tolerancia_configurable(tpl):
    from core.pricing import PriceParams
    strict = validate(tpl.data, tpl.references, PriceParams(tol_pct=2))
    loose = validate(tpl.data, tpl.references, PriceParams(tol_pct=20))
    assert len(rows(loose, "Factor distinto al esperado")) < len(rows(strict, "Factor distinto al esperado"))

# ---------------------------------------------------------------- 4. Formato
def test_status_scope_opciones(issues):
    assert len(rows(issues, "Status con formato inconsistente")) == 16
    assert len(rows(issues, "Published Scope con formato inconsistente")) == 16
    assert len(rows(issues, "Published Scope distinto al estándar del archivo")) == 2
    op = rows(issues, "Nombre de opción inconsistente")
    assert set(op["valor_actual"]) == {"Color", "Medidas", "MEDIDA"} and len(op) == 88


def test_handle_formato(issues):
    h = rows(issues, "Handle con mayúsculas o símbolos")
    assert "ip-1015hsa(gy)" in set(h["handle"])
    assert h.loc[h["handle"] == "ip-1015hsa(gy)", "sugerencia"].iloc[0] == "ip-1015hsa-gy"


def test_formato_sintetico(tpl, params):
    d = mini(tpl)
    d.loc[d.index[0], "Image Src"] = "www.sin-protocolo.com/a.png"
    d.loc[d.index[1], "Gid shopify"] = "gid://shopify/Product/123"
    d.loc[d.index[2], "Body HTML"] = "Texto plano sin etiquetas"
    d.loc[d.index[3], "Peso (Kg)"] = "dos kilos"
    d.loc[d.index[4], "Unidad de medida"] = "PZA"
    d.loc[d.index[5], "Status"] = "PUBLICADO"
    iss = validate(d, tpl.references, params)
    for regla in ["URL de imagen inválida", "GID inválido", "Body HTML sin etiquetas", "Peso no numérico",
                  "Unidad no autorizada", "Status fuera del estándar"]:
        assert len(rows(iss, regla)) >= 1, regla
    assert rows(iss, "Unidad no autorizada")["sugerencia"].iloc[0] == "PIEZA"

# ---------------------------------------------------------------- 5. Catálogo / jerarquía
def test_tipos(issues):
    t = issues[issues["familia"] == "Catálogo/jerarquía"]
    tipos = t[t["regla"].str.contains("Tipo")]
    assert len(tipos) == 22 and (tipos["severidad"] == "Crítico").sum() == 15


def test_gid_y_categoria(issues):
    assert len(rows(issues, "GID de nivel superior")) == 405
    assert len(rows(issues, "Categoría inexistente")) == 1
    assert len(rows(issues, "GID no corresponde a la categoría")) == 0


def test_gid_de_otra_categoria(tpl, params):
    d = tpl.data[tpl.data["Categoria"].notna()].head(1).copy()
    d["Gid shopify"] = "gid://shopify/TaxonomyCategory/co-1"
    iss = validate(d, tpl.references, params)
    r = rows(iss, "GID no corresponde a la categoría")
    assert len(r) == 1 and r["severidad"].iloc[0] == "Crítico"


def test_columnas_y_resumen(issues, tpl):
    assert list(issues.columns[:3]) == ["fila_excel", "handle", "sku"]
    assert {"regla", "campo", "detalle", "severidad", "valor_actual", "sugerencia"} <= set(issues.columns)
    s = summarize(issues, tpl.data)
    assert s["filas"] == 1517 and s["productos"] == 530 and s["variantes"] == 576

import pytest
from core.pricing import PriceParams, calc_price, factor_by_vendor, preview, recalc_prices
from core.utils import parse_number


def test_formula():
    p = PriceParams(19.704, 2.0, 16)
    assert p.multiplier == pytest.approx(45.71328)
    assert calc_price(422.5, p) == 19313.86
    assert calc_price("1,885.00", p) == 86169.53


def test_reproduce_precios_fyne(tpl, params):
    d = tpl.data[tpl.data["Vendor"] == "FYNE AUDIO"]
    d = d[d["variant cost"].notna()]
    assert len(d) == 88
    for c, p in zip(d["variant cost"], d["variant price"]):
        assert abs(calc_price(c, params) - round(float(p), 2)) <= 0.01


def test_factor_por_vendor(tpl, params):
    f = factor_by_vendor(tpl.data, params).set_index("vendor")
    assert f.loc["FYNE AUDIO", "cuadra"] and f.loc["MCINTOSH", "cuadra"]
    assert not f.loc["CLARUS", "cuadra"]
    assert f.loc["FYNE AUDIO", "tc_x_factor_implicito"] == pytest.approx(39.408, abs=1e-3)
    # WiiM = factor FYNE sin IVA
    assert f.loc["WIIM", "factor_mediano"] * 1.16 == pytest.approx(45.71328, abs=1e-3)


def test_preview_y_recalculo(tpl, params):
    pv = preview(tpl.data, params)
    assert len(pv) == 5 and {"costo_usd", "precio_calculado", "factor_actual"} <= set(pv.columns)
    d = tpl.data[tpl.data["Vendor"] == "CLARUS"].head(20)
    new, log = recalc_prices(d, params)
    assert len(log) > 0 and all(l["antes"] for l in log)          # el precio original queda en bitácora
    i = d.index[d["variant cost"].notna()][0]
    assert new.at[i, "variant price"] == calc_price(d.at[i, "variant cost"], params)

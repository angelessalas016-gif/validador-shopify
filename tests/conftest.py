import os, sys
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core.loader import load
from core.pricing import PriceParams
from core.validators import validate

TEMPLATE = os.path.join(ROOT, "data", "Productos Rocketerías.xlsx")
FYNE_PDF = os.path.join(ROOT, "data", "FYNE_NOVIEMBRE_2026.pdf")
FYNE_XLSX = os.path.join(ROOT, "data", "FYNE_NOVIEMBRE_2026.xlsx")


@pytest.fixture(scope="session")
def tpl():
    return load(TEMPLATE)


@pytest.fixture(scope="session")
def params():
    return PriceParams()


@pytest.fixture(scope="session")
def issues(tpl, params):
    return validate(tpl.data, tpl.references, params)


def rows(issues, regla, **kw):
    s = issues[issues["regla"] == regla]
    for k, v in kw.items():
        s = s[s[k] == v]
    return s


def mini(tpl, n=6):
    """Primeras filas reales de la plantilla (copia) para escenarios sintéticos."""
    return tpl.data.head(n).copy()

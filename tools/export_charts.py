"""Exporta las gráficas del análisis a docs/img (para el Word)."""
import os, sys
sys.path.insert(0, os.getcwd())
from core.loader import load
from core.pipeline import run_template
from core.pricing import PriceParams
from core import charts
r = load("data/Productos Rocketerías.xlsx"); p = PriceParams(); res = run_template(r, p)
figs = {"reglas": charts.issues_by_rule(res.issues_after), "campos": charts.issues_by_field(res.issues_after),
        "factor": charts.factor_histogram(res.processed, p.multiplier, p.tol_pct),
        "vendor": charts.pct_rows_by_vendor(res.processed, res.issues_after),
        "antes_despues": charts.before_after(res.issues_before, res.issues_after)}
for k, f in figs.items():
    f.savefig(f"docs/img/{k}.png", dpi=150, bbox_inches="tight")
    print(k, f.get_size_inches())

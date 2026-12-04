import io
import pandas as pd
from core import config as C
from core.pipeline import run_template
from core.report import build_excel, export_frame, summary_table, time_savings, to_csv_bytes


def test_excel_y_csv(tpl, params):
    res = run_template(tpl, params)
    sav = time_savings(len(res.processed), 30, res.seconds)
    assert sav["manual_horas"] == round(1517 * 30 / 3600, 2)
    summ = summary_table(res.summary_before, res.summary_after, sav, params, len(res.changes), "x.xlsx", "plantilla")
    data = build_excel(res.processed, summ, res.issues_after, res.changes)
    x = pd.read_excel(io.BytesIO(data), sheet_name=None)
    assert list(x) == ["Productos Mirna", "Resumen", "Incidencias", "Cambios aplicados"]
    assert list(x["Productos Mirna"].columns) == C.TEMPLATE_COLUMNS and len(x["Productos Mirna"]) == 1517
    csv = pd.read_csv(io.BytesIO(to_csv_bytes(export_frame(res.processed))), dtype=object)
    assert list(csv.columns) == C.TEMPLATE_COLUMNS
    assert to_csv_bytes(res.issues_after)[:3] == b"\xef\xbb\xbf"

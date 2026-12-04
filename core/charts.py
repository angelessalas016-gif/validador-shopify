"""Gráficas (matplotlib) sobre los datos YA procesados. Cada función devuelve una Figure.

Colores: severidad = paleta de estado (Crítico rojo, Advertencia ámbar, Info gris) acompañada
siempre de su etiqueta en la leyenda; series = azul de un solo tono; ejes y rejilla recesivos.
"""
from __future__ import annotations
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import config as C
from .utils import is_blank, norm_key, parse_number

SEV_COLORS = {"Crítico": "#dc3c3d", "Advertencia": "#fbb315", "Info": "#a8a8a8"}
BLUE, BLUE_LIGHT, GRAY = "#257de0", "#b6d5f8", "#c2c2c2"
INK, INK2, GRID = "#191919", "#666666", "#e7e7e7"


def _style(ax, title, xlabel=None, ylabel=None):
    ax.set_title(title, loc="left", fontsize=12, color=INK, fontweight="bold", pad=10)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    for s in ["left", "bottom"]:
        ax.spines[s].set_color(GRAY)
    ax.tick_params(colors=INK2, labelsize=9)
    if xlabel: ax.set_xlabel(xlabel, color=INK2, fontsize=9)
    if ylabel: ax.set_ylabel(ylabel, color=INK2, fontsize=9)
    ax.set_axisbelow(True)


def _empty(title):
    fig, ax = plt.subplots(figsize=(8, 2))
    ax.axis("off")
    ax.text(0.5, 0.5, f"{title}: sin datos", ha="center", va="center", color=INK2)
    return fig


def issues_by_rule(issues: pd.DataFrame, top: int = 15):
    """Barras horizontales apiladas: incidencias por regla, por severidad."""
    title = "Incidencias por regla y severidad"
    if issues.empty:
        return _empty(title)
    t = issues.pivot_table(index="regla", columns="severidad", values="fila_excel", aggfunc="count", fill_value=0)
    t = t.reindex(columns=[s for s in C.SEVERITIES if s in t.columns])
    t = t.loc[t.sum(axis=1).sort_values(ascending=False).index[:top]][::-1]
    fig, ax = plt.subplots(figsize=(9, 0.38 * len(t) + 1.4))
    left = np.zeros(len(t))
    for sev in t.columns:
        ax.barh(t.index, t[sev], left=left, color=SEV_COLORS[sev], label=sev, height=0.62,
                edgecolor="white", linewidth=1.5)
        left += t[sev].values
    for y, v in enumerate(left):
        ax.text(v + left.max() * 0.01, y, f"{int(v):,}", va="center", fontsize=8, color=INK2)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    _style(ax, title, "número de incidencias")
    ax.legend(frameon=False, fontsize=9, loc="lower right", title="Severidad", title_fontsize=9)
    ax.set_xlim(0, left.max() * 1.1)
    fig.tight_layout()
    return fig


def issues_by_field(issues: pd.DataFrame, top: int = 12):
    title = "Campos con más incidencias"
    if issues.empty:
        return _empty(title)
    s = issues["campo"].value_counts().head(top)[::-1]
    fig, ax = plt.subplots(figsize=(8, 0.36 * len(s) + 1.3))
    ax.barh(s.index, s.values, color=BLUE, height=0.6)
    for y, v in enumerate(s.values):
        ax.text(v + s.max() * 0.01, y, f"{v:,}", va="center", fontsize=8, color=INK2)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    _style(ax, title, "número de incidencias")
    ax.set_xlim(0, s.max() * 1.12)
    fig.tight_layout()
    return fig


def factor_histogram(df: pd.DataFrame, expected: float, tol_pct: float):
    """Histograma de precio/costo con la banda permitida (esperado ± tolerancia)."""
    title = "Factor precio/costo por variante"
    f = []
    for p, c in zip(df.get(C.PRICE, []), df.get(C.COST, [])):
        p, _ = parse_number(p); c, _ = parse_number(c)
        if p and c and c > 0:
            f.append(p / c)
    if not f:
        return _empty(title)
    f = np.array(f)
    lo, hi = expected * (1 - tol_pct / 100), expected * (1 + tol_pct / 100)
    # Los factores < 10 (precio ≈ costo) se resumen en texto para no aplastar la escala
    low = f[f < 10]
    g = f[f >= 10]
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.axvspan(lo, hi, color=BLUE_LIGHT, alpha=0.7, label=f"banda permitida {lo:.2f}–{hi:.2f}", zorder=0)
    ax.axvline(expected, color=BLUE, linewidth=2, label=f"esperado {expected:.2f}", zorder=3)
    if len(g):
        x0 = np.floor(min(g.min(), lo)) - 1
        x1 = np.ceil(max(g.max(), hi)) + 1
        bins = np.arange(x0, x1 + 0.5, 0.5)
        inside = (g >= lo) & (g <= hi)
        ax.hist([g[inside], g[~inside]], bins=bins, stacked=True, color=["#4f8fd8", "#8a8a8a"],
                label=["dentro de banda", "fuera de banda"], edgecolor="white", linewidth=0.8, zorder=2)
        ax.set_xlim(x0, x1)
        ax.set_ylim(0, ax.get_ylim()[1] * 1.3)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    _style(ax, title, "precio (MXN) / costo (USD)", "variantes")
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    if len(low):
        ax.text(0.99, 0.97, f"Fuera de escala: {len(low)} variantes con factor < 10\n(mín {low.min():.2f}; precio ≈ costo)",
                transform=ax.transAxes, ha="right", va="top", fontsize=8, color=INK,
                bbox=dict(boxstyle="round,pad=0.4", fc="#fdeaea", ec=SEV_COLORS["Crítico"], lw=0.8))
    fig.tight_layout()
    return fig


def pct_rows_by_vendor(df: pd.DataFrame, issues: pd.DataFrame, severities=("Crítico", "Advertencia")):
    title = "% de filas con incidencias por Vendor"
    if "Vendor" not in df.columns or df.empty:
        return _empty(title)
    bad = set(issues.loc[issues["severidad"].isin(severities), "fila_excel"])
    v = df["Vendor"].map(lambda x: norm_key(x) if not is_blank(x) else "(sin vendor)")
    t = pd.DataFrame({"vendor": v, "bad": df[C.ROW_COL].isin(bad)}).groupby("vendor")["bad"].agg(["mean", "size"])
    t = t.sort_values("mean")
    fig, ax = plt.subplots(figsize=(8, 0.4 * len(t) + 1.3))
    ax.barh(t.index, 100 * t["mean"], color=BLUE, height=0.6)
    for y, (m, n) in enumerate(zip(t["mean"], t["size"])):
        ax.text(100 * m + 1, y, f"{100*m:.0f}%  (n={n})", va="center", fontsize=8, color=INK2)
    ax.set_xlim(0, 115)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    _style(ax, f"{title} ({' / '.join(severities)})", "% de filas del Vendor")
    fig.tight_layout()
    return fig


def before_after(before: pd.DataFrame, after: pd.DataFrame):
    title = "Incidencias antes vs después de estandarizar"
    fams = C.FAMILIES
    b = before["familia"].value_counts().reindex(fams, fill_value=0)
    a = after["familia"].value_counts().reindex(fams, fill_value=0)
    x = np.arange(len(fams))
    fig, ax = plt.subplots(figsize=(9, 3.6))
    w = 0.38
    ax.bar(x - w / 2 - 0.01, b.values, w, color=GRAY, label="antes")
    ax.bar(x + w / 2 + 0.01, a.values, w, color=BLUE, label="después")
    for i, (bv, av) in enumerate(zip(b.values, a.values)):
        ax.text(i - w / 2, bv, f"{bv:,}", ha="center", va="bottom", fontsize=8, color=INK2)
        ax.text(i + w / 2, av, f"{av:,}", ha="center", va="bottom", fontsize=8, color=INK)
        if bv and av != bv:
            top = max(b.max(), a.max(), 1)
            ax.text(i, max(bv, av) + top * 0.09, f"{100*(av/bv-1):+.0f}%", ha="center", fontsize=9,
                    color="#006c10" if av < bv else SEV_COLORS["Crítico"], fontweight="bold")
    ax.set_xticks(x, fams)
    ax.set_ylim(0, max(b.max(), a.max(), 1) * 1.3)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    _style(ax, title, None, "incidencias")
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    return fig


def severity_donutless(summary_before: dict, summary_after: dict):
    """Barras de severidad (antes/después) — alternativa legible a un pastel."""
    sev = ["criticas", "advertencias", "info"]
    labels = ["Crítico", "Advertencia", "Info"]
    fig, ax = plt.subplots(figsize=(7, 2.6))
    y = np.arange(2)
    left = np.zeros(2)
    for k, lab in zip(sev, labels):
        vals = np.array([summary_before[k], summary_after[k]])
        ax.barh(y, vals, left=left, color=SEV_COLORS[lab], label=lab, edgecolor="white", linewidth=1.5, height=0.55)
        left += vals
    ax.set_yticks(y, ["antes", "después"])
    ax.invert_yaxis()
    _style(ax, "Incidencias por severidad", "incidencias")
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="lower right")
    fig.tight_layout()
    return fig

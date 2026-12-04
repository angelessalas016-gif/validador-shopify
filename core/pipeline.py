"""Orquestación de extremo a extremo (la usan la app y la notebook por igual)."""
from __future__ import annotations
import time
from dataclasses import dataclass, field
import pandas as pd

from . import config as C
from .loader import LoadResult
from .pricing import PriceParams, recalc_prices
from .standardizer import standardize, LOG_COLUMNS
from .supplier import convert, enrich_from_template, pending_fields, reconcile, suggest_mapping
from .validators import validate, summarize, variant_mask


@dataclass
class Result:
    kind: str
    original: pd.DataFrame
    processed: pd.DataFrame
    issues_before: pd.DataFrame
    issues_after: pd.DataFrame
    changes: pd.DataFrame
    summary_before: dict
    summary_after: dict
    seconds: float
    extra: dict = field(default_factory=dict)


def run_template(lr: LoadResult, params: PriceParams, options=None, typos=None, recalc=False,
                 vendor_factors=None) -> Result:
    t0 = time.perf_counter()
    df = lr.data
    before = validate(df, lr.references, params, vendor_factors)
    std, log = standardize(df, options, typos)
    if recalc:
        std, plog = recalc_prices(std, params, variant_mask(std))
        log = pd.concat([log, pd.DataFrame(plog, columns=LOG_COLUMNS)], ignore_index=True)
    after = validate(std, lr.references, params, vendor_factors)
    secs = time.perf_counter() - t0
    return Result("plantilla", df, std, before, after, log, summarize(before, df), summarize(after, std), secs)


def run_supplier(lr: LoadResult, params: PriceParams, mapping=None, template: pd.DataFrame | None = None,
                 options=None, typos=None, use_existing_handles=True, enrich=True, vendor_factors=None) -> Result:
    t0 = time.perf_counter()
    mapping = mapping or suggest_mapping(lr.data.columns)
    conv, sup_issues, notes = convert(lr.data, mapping, params, template, use_existing_handles)
    log_parts = []
    if template is not None and enrich:
        conv, elog = enrich_from_template(conv, template)
        log_parts.append(elog)
    before = pd.concat([sup_issues, validate(conv, lr.references, params, vendor_factors)], ignore_index=True)
    std, slog = standardize(conv, options, typos)
    log_parts.append(slog)
    after = pd.concat([sup_issues, validate(std, lr.references, params, vendor_factors)], ignore_index=True)
    log = pd.concat(log_parts, ignore_index=True) if log_parts else pd.DataFrame(columns=LOG_COLUMNS)
    extra = {"mapeo": mapping, "notas": notes, "pendientes": pending_fields(std)}
    if template is not None:
        extra["conciliacion"] = reconcile(std, template, params)
    secs = time.perf_counter() - t0
    return Result("proveedor", lr.data, std, before, after, log, summarize(before, conv), summarize(after, std), secs, extra)

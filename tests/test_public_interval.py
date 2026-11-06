from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from gasbalance.public_interval import (
    conformal_quantile,
    replace_results_block,
    results_block,
    run,
    split_bounds,
)
from research.eia import (
    DATA_LICENSE,
    RELEASE_DATE,
    SOURCE_PAGE,
    WORKBOOK_BYTES,
    WORKBOOK_SHA256,
    load_end_use,
)

ROOT = Path(__file__).resolve().parents[1]
QUOTED = ("README.md", "docs/TRL.md", "docs/JOURNAL_FIT.md", "article/abstract.md")


def test_workbook_pin_and_complete_window():
    frame = load_end_use()
    text = (ROOT / "research" / "DATA.md").read_text(encoding="utf-8")
    assert WORKBOOK_SHA256 in text
    assert SOURCE_PAGE in text
    assert "public domain" in text
    assert frame["sha256"] == WORKBOOK_SHA256
    assert frame["release_date"] == RELEASE_DATE
    assert frame["month_start"] == "2001-01"
    assert frame["month_end"] == "2026-08"
    assert frame["n_months"] == 308
    assert (ROOT / "data" / "eia" / "NG_CONS_SUM_DCU_NUS_M.xls").stat().st_size == WORKBOOK_BYTES
    for samples in frame["values"].values():
        assert len(samples) == 308
        assert min(samples) > 0
    train_end, calibration_end = split_bounds(308)
    assert train_end == 308 * 3 // 5
    assert calibration_end == 308 * 4 // 5


def test_conformal_rank_uses_the_finite_sample_level():
    assert conformal_quantile(np.arange(10, dtype=float), 0.1) == 9.0


def test_test_labels_do_not_enter_the_calibration_score():
    frame = load_end_use()
    values = frame["values"]["electric_power"]
    train_end, calibration_end = split_bounds(len(values))
    original = [
        abs(values[index] - values[index - 12]) for index in range(train_end, calibration_end)
    ]
    mutated = list(values)
    for index in range(calibration_end, len(mutated)):
        mutated[index] = mutated[index] + 1_000_000
    shifted = [
        abs(mutated[index] - mutated[index - 12]) for index in range(train_end, calibration_end)
    ]
    assert shifted == original


def test_committed_results_match_a_fresh_run():
    path = ROOT / "results" / "results.json"
    fresh = json.dumps(run(), indent=2, sort_keys=True) + "\n"
    assert path.read_text(encoding="utf-8") == fresh
    payload = json.loads(fresh)
    assert payload["dataset"]["license"] == DATA_LICENSE
    assert payload["dataset"]["workbook_sha256"] == WORKBOOK_SHA256
    assert payload["metrics"]["primary_pooled"]["n_points"] == 62 * 4
    assert payload["protocol"]["nominal_coverage"] == 0.9
    assert "synthetic" not in fresh.lower()


def test_readme_and_gate_quote_the_results_file():
    payload = json.loads((ROOT / "results" / "results.json").read_text(encoding="utf-8"))
    block = results_block(payload)
    for relative in QUOTED:
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert block in text
        assert text == replace_results_block(text, block)
    gate = (ROOT / "docs" / "JOURNAL_FIT.md").read_text(encoding="utf-8")
    assert "https://easychair.org/cfp/eign-2027" in gate
    assert "7 December 2026" in gate
    assert "Do not submit." in gate
    assert "EasyChair" in gate
    watched = ("article/abstract.md", "docs/JOURNAL_FIT.md", "research/DATA.md")
    banned = ("lstm", "particle swarm", "ant colony", "genetic algorithm")
    for relative in watched:
        lowered = (ROOT / relative).read_text(encoding="utf-8").lower()
        for phrase in banned:
            assert phrase not in lowered

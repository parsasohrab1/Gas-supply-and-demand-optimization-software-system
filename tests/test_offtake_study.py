import numpy as np
import pandas as pd
import pytest

from gasbalance import offtake_study as o


def synth(n=1000, seed=0, start="2022-01-01"):
    """Synthetic demand and temperature (tests only)."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=n, freq="D")
    t = 10 - 10 * np.cos(2 * np.pi * idx.dayofyear / 365.25) + rng.normal(0, 2, n)
    y = 300 + 12 * np.clip(16 - t, 0, None) - 15 * (idx.dayofweek >= 5) + rng.normal(0, 8, n)
    return pd.Series(y, idx, name="y"), pd.Series(t, idx, name="t")


def raw_entsog(point="DIS-1", days=10):
    d = pd.date_range("2024-01-01", periods=days, freq="D")
    rows = []
    for i, day in enumerate(d):
        off = "+01:00"
        rows.append(dict(pointKey=point, directionKey="exit", periodFrom=f"{day:%Y-%m-%d}T06:00:00{off}", value=1e9 + i * 1e6,
                         lastUpdateDateTime="2024-02-01T10:00:00Z", flowStatus="Confirmed"))
        rows.append(dict(pointKey=point, directionKey="exit", periodFrom=f"{day:%Y-%m-%d}T06:00:00{off}", value=2e9,
                         lastUpdateDateTime="2024-03-01T10:00:00Z", flowStatus="Provisional"))
    rows.append(dict(pointKey="OTHER", directionKey="exit", periodFrom="2024-01-01T06:00:00+01:00", value=5, lastUpdateDateTime="x", flowStatus="x"))
    rows.append(dict(pointKey=point, directionKey="entry", periodFrom="2024-01-01T06:00:00+01:00", value=5, lastUpdateDateTime="x", flowStatus="x"))
    return pd.DataFrame(rows)


def test_clean_entsog_keeps_latest_update_and_units():
    s, prov = o.clean_entsog(raw_entsog(), "DIS-1")
    assert len(s) == 10 and (s == 2000.0).all() and 45 < prov < 55


def test_clean_entsog_mixed_offsets():
    r = raw_entsog()
    r.loc[0, "periodFrom"] = "2024-01-01T05:00:00+00:00"
    s, _ = o.clean_entsog(r, "DIS-1")
    assert s.index.is_unique and len(s) == 10


def test_flag_outliers():
    y, _ = synth(60)
    y.iloc[10], y.iloc[20], y.iloc[30] = -5, 5, 5000
    z = o.flag_outliers(y)
    assert z.iloc[[10, 20, 30]].isna().all() and z.notna().sum() == 57


@pytest.mark.parametrize("input_set", o.INPUT_SETS)
def test_build_uses_only_past_demand(input_set):
    y, t = synth(80)
    f = o.build(y, t, input_set)
    k = 2 if input_set.startswith("demand known") else 1
    day = f.index[20]
    assert np.isclose(f.loc[day, "base"], y.loc[day - pd.Timedelta(days=k)])
    assert np.isclose(f.loc[day, "target"], y.loc[day] - f.loc[day, "base"])
    if input_set == "no temperature":
        assert not any(c.startswith("t") and c != "target" for c in f.columns)
    if input_set == "past temperature only":
        assert "t0" not in f.columns and "t1" in f.columns


@pytest.mark.parametrize("kind", ["ridge", "random forest", "gradient boosting"])
def test_make_model_fits(kind):
    y, t = synth(300)
    f = o.build(y, t)
    X = f.drop(columns=["base", "target", "y"]).to_numpy()
    m = o.make_model(kind).fit(X, f["target"].to_numpy())
    assert m.predict(X).shape == (len(f),)


def test_monthly_forecast_uses_earlier_days_only():
    y, t = synth(900)
    f = o.build(y, t)
    p = o.monthly_forecast(f, "ridge", "2024-03-01")
    assert p.index.min() >= pd.Timestamp("2024-03-01")


def test_references_metrics_bootstrap_margin():
    y, t = synth(900)
    idx = y.index[-100:]
    refs = o.reference_forecasts(y, idx)
    assert np.isclose(refs["previous day"].iloc[5], y.loc[idx[5] - pd.Timedelta(days=1)])
    m = o.metrics([1.0, 2.0], [2.0, 4.0])
    assert m["mae"] == 1.5 and m["bias"] == 1.5 and np.isclose(m["mape"], 100.0)
    rng = np.random.default_rng(0)
    a, b = rng.normal(0, 1, 200), rng.normal(0, 3, 200)
    lo, hi = o.block_bootstrap_diff(a, b, n_boot=300)
    assert lo < hi < 0
    tm = o.trailing_margin(np.r_[rng.normal(0, 1, 300)])
    assert len(tm) == 210 and 0.8 < tm["covered"].mean() <= 1


def test_study_zone_and_table1():
    y, t = synth(1100)
    y.iloc[100] = np.nan
    r = o.study_zone(y, t, test_start="2024-06-01", n_boot=100)
    assert r["best"] in ("ridge", "random forest", "gradient boosting")
    assert set(r["inputs"]) == set(o.INPUT_SETS) and r["models"]["ridge"]["mae"] < r["models"]["previous week"]["mae"]
    assert set(r["margin"]) == {"previous day", r["best"]} and r["_series"]["truth"].notna().all()
    t1 = o.table1(y, 12.5)
    assert t1["missing_days"] == 1 and t1["provisional_pct"] == 12.5


def test_downloaders_with_mocked_requests(monkeypatch):
    import requests

    class R:
        def __init__(self, code, js):
            self.status_code, self._js = code, js

        def json(self):
            return self._js

        def raise_for_status(self):
            pass

    def fake_get(url, params=None, timeout=0):
        if "entsog" in url:
            return R(200 if params["from"].startswith("2022") else 404, {"operationalData": [{"a": 1}]})
        return R(200, {"properties": {"parameter": {"T2M": {"20240101": 5.0, "20240102": -999.0}}}})

    monkeypatch.setattr(requests, "get", fake_get)
    d = o.download_entsog(o.ZONES["Italy"], "2022-01-01", "2023-12-31")
    assert len(d) == 1
    t = o.download_temperature(45.0, 9.0, "2024-01-01", "2024-01-02")
    assert t.iloc[0] == 5.0 and np.isnan(t.iloc[1])
    monkeypatch.setattr(requests, "get", lambda *a, **k: R(404, {}))
    assert o.download_entsog(o.ZONES["Italy"], "2022-01-01", "2022-12-31").empty

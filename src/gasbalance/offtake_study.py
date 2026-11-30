"""Day-ahead forecasting of gas distribution offtake in three zones (NL L-gas, BE H-gas, IT) from open data.

Data: ENTSOG Transparency Platform (physical flow, exit, daily, kWh/d) and NASA POWER daily 2 m temperature.
Protocol: models learn the change from the previous day; each month of the test years is predicted by a model fitted on
all earlier days; references are the previous-day and previous-week values; block-bootstrap intervals; trailing-window
95 % balancing margin. Hyperparameters are fixed in advance and never tuned on the test period.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ZONES = {
    "Netherlands (L-gas)": {"operator": "NL-TSO-0001", "point": "DIS-00201", "lat": 52.10, "lon": 5.18},
    "Belgium (H-gas)": {"operator": "BE-TSO-0001", "point": "DIS-00191", "lat": 50.85, "lon": 4.35},
    "Italy": {"operator": "IT-TSO-0001", "point": "DIS-00005", "lat": 45.46, "lon": 9.19},
}
ENTSOG = "https://transparency.entsog.eu/api/v1/operationalData"
POWER = "https://power.larc.nasa.gov/api/temporal/daily/point"
INPUT_SETS = ["full", "past temperature only", "no temperature", "demand known only to two days before"]


# ---------------------------------------------------------------- data
def clean_entsog(raw: pd.DataFrame, point: str) -> tuple[pd.Series, float]:
    """Latest update per gas day for one point (exit); returns GWh/day series and the share of provisional records."""
    d = raw[(raw["pointKey"] == point) & (raw["directionKey"].str.lower() == "exit")].copy()
    d["day"] = pd.to_datetime(d["periodFrom"].astype(str).str[:10])   # gas day = local date of the period start (offsets differ in summer and winter)
    d["upd"] = pd.to_datetime(d["lastUpdateDateTime"], errors="coerce", utc=True)
    prov = float((d["flowStatus"].astype(str).str.lower() == "provisional").mean() * 100) if len(d) else float("nan")
    d = d.sort_values("upd").groupby("day").tail(1).set_index("day").sort_index()
    s = pd.to_numeric(d["value"], errors="coerce") / 1e6
    return s.rename("y"), prov


def flag_outliers(s: pd.Series) -> pd.Series:
    """Non-positive values and values below 20 % or above three times a centred 15-day median become missing."""
    med = s.rolling(15, center=True, min_periods=5).median()
    bad = (s <= 0) | (s < 0.2 * med) | (s > 3 * med)
    return s.mask(bad)


def download_entsog(zone: dict, start: str, end: str) -> pd.DataFrame:
    import requests
    parts = []
    for y in range(int(start[:4]), int(end[:4]) + 1):
        r = requests.get(ENTSOG, params={"from": f"{y}-01-01", "to": f"{y}-12-31", "indicator": "Physical Flow", "periodType": "day",
                                          "operatorKey": zone["operator"], "pointKey": zone["point"], "limit": -1}, timeout=180)
        if r.status_code == 200:
            parts.append(pd.DataFrame(r.json().get("operationalData", [])))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def download_temperature(lat: float, lon: float, start: str, end: str) -> pd.Series:
    import requests
    r = requests.get(POWER, params={"parameters": "T2M", "community": "RE", "latitude": lat, "longitude": lon,
                                    "start": start.replace("-", ""), "end": end.replace("-", ""), "format": "JSON"}, timeout=120)
    r.raise_for_status()
    t = r.json()["properties"]["parameter"]["T2M"]
    s = pd.Series(t)
    s.index = pd.to_datetime(s.index, format="%Y%m%d")
    return s.where(s > -900).rename("t")


# ---------------------------------------------------------------- features
def build(y: pd.Series, t: pd.Series, input_set: str = "full") -> pd.DataFrame:
    """Rows indexed by target day; only past demand is used. `base` is the value the model's change is added to."""
    d = pd.DataFrame({"y": y}).join(t, how="left")
    d = d.reindex(pd.date_range(d.index.min(), d.index.max(), freq="D"))
    k = 2 if input_set == "demand known only to two days before" else 1
    f = pd.DataFrame(index=d.index)
    f["base"] = d["y"].shift(k)
    f["lag1"], f["lag2"], f["lag7"] = d["y"].shift(k), d["y"].shift(k + 1), d["y"].shift(7)
    f["mean7"] = d["y"].shift(k).rolling(7).mean()
    for w in range(1, 7):
        f[f"wd{w}"] = (d.index.dayofweek == w).astype(float)
    doy = d.index.dayofyear.to_numpy()
    f["sin"], f["cos"] = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    if input_set in ("full",):
        f["t0"], f["t1"] = d["t"], d["t"].shift(1)
        f["t3"] = d["t"].rolling(3).mean()
        f["hdd"] = (16 - d["t"]).clip(lower=0)
        f["dt"] = d["t"] - d["t"].shift(1)
    elif input_set == "past temperature only":
        f["t1"] = d["t"].shift(1)
        f["t3"] = d["t"].shift(1).rolling(3).mean()
        f["hdd"] = (16 - d["t"].shift(1)).clip(lower=0)
        f["dt"] = d["t"].shift(1) - d["t"].shift(2)
    elif input_set == "demand known only to two days before":
        f["t0"], f["t1"] = d["t"], d["t"].shift(1)
        f["t3"] = d["t"].rolling(3).mean()
        f["hdd"] = (16 - d["t"]).clip(lower=0)
        f["dt"] = d["t"] - d["t"].shift(1)
    f["target"] = d["y"] - f["base"]
    f["y"] = d["y"]
    return f.dropna()


def make_model(kind: str, seed: int = 0):
    if kind == "ridge":
        return make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-3, 3, 13)))
    if kind == "random forest":
        return RandomForestRegressor(n_estimators=200, min_samples_leaf=3, max_features=0.6, random_state=seed, n_jobs=-1)
    return HistGradientBoostingRegressor(learning_rate=0.05, max_iter=300, random_state=seed)


# ---------------------------------------------------------------- forecasting and metrics
def monthly_forecast(f: pd.DataFrame, kind: str, test_start: str, seed: int = 0) -> pd.Series:
    """Each month from test_start is predicted by a model fitted on all earlier days."""
    X = f.drop(columns=["base", "target", "y"])
    out = []
    months = pd.period_range(pd.Timestamp(test_start), f.index.max(), freq="M")
    for m in months:
        te = f[(f.index >= m.start_time) & (f.index <= m.end_time)]
        tr = f[f.index < m.start_time]
        if len(te) == 0 or len(tr) < 100:
            continue
        mdl = make_model(kind, seed).fit(X.loc[tr.index].to_numpy(), tr["target"].to_numpy())
        out.append(pd.Series(te["base"].to_numpy() + mdl.predict(X.loc[te.index].to_numpy()), index=te.index))
    return pd.concat(out)


def reference_forecasts(y: pd.Series, index: pd.DatetimeIndex) -> dict[str, pd.Series]:
    full = y.reindex(pd.date_range(y.index.min(), y.index.max(), freq="D"))
    return {"previous day": full.shift(1).reindex(index), "previous week": full.shift(7).reindex(index)}


def metrics(y, p) -> dict:
    e = np.asarray(p) - np.asarray(y)
    return {"mae": float(np.mean(np.abs(e))), "rmse": float(np.sqrt(np.mean(e ** 2))),
            "mape": float(np.mean(np.abs(e) / np.asarray(y)) * 100), "bias": float(np.mean(e))}


def block_bootstrap_diff(err_a, err_b, block: int = 7, n_boot: int = 3000, seed: int = 0) -> tuple[float, float]:
    """95 % interval of mean(|err_a|) - mean(|err_b|), resampling consecutive blocks of days."""
    a, b = np.abs(np.asarray(err_a)), np.abs(np.asarray(err_b))
    n = len(a)
    nb = int(np.ceil(n / block))
    starts = np.arange(0, n - block + 1)
    rng = np.random.default_rng(seed)
    v = np.empty(n_boot)
    for i in range(n_boot):
        idx = (rng.choice(starts, nb)[:, None] + np.arange(block)).ravel()[:n]
        v[i] = a[idx].mean() - b[idx].mean()
    return float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))


def trailing_margin(err, window: int = 90, q: float = 0.95) -> pd.DataFrame:
    """Margin of each day = q-quantile of the absolute errors of the preceding `window` days; covered when |error| <= margin."""
    e = pd.Series(np.abs(np.asarray(err)))
    marg = e.shift(1).rolling(window).quantile(q)
    ok = marg.notna()
    return pd.DataFrame({"margin": marg[ok].to_numpy(), "covered": (e[ok] <= marg[ok]).to_numpy()})


def study_zone(y: pd.Series, t: pd.Series, test_start: str = "2024-01-01", seed: int = 0, n_boot: int = 3000) -> dict:
    y = flag_outliers(y)
    f = build(y, t, "full")
    kinds = ["ridge", "random forest", "gradient boosting"]
    preds = {k: monthly_forecast(f, k, test_start, seed) for k in kinds}
    idx = preds["random forest"].index
    refs = reference_forecasts(y, idx)
    truth = y.reindex(idx)
    ok = truth.notna() & refs["previous day"].notna() & refs["previous week"].notna()
    all_p = {**refs, **{k: v for k, v in preds.items()}}
    res = {"n_test_days": int(ok.sum()), "models": {}}
    ref_err = (refs["previous day"][ok] - truth[ok]).to_numpy()
    for name, p in all_p.items():
        r = metrics(truth[ok], p.reindex(idx)[ok])
        if name != "previous day":
            r["mae_diff_ci"] = list(block_bootstrap_diff(p.reindex(idx)[ok] - truth[ok], ref_err, n_boot=n_boot, seed=seed))
        res["models"][name] = r
    best = min(kinds, key=lambda k: res["models"][k]["mae"])
    res["best"] = best
    res["inputs"] = {}
    for s in INPUT_SETS:
        fs = f if s == "full" else build(y, t, s)
        p = monthly_forecast(fs, best, test_start, seed)
        i2 = p.index.intersection(truth[ok].index)
        res["inputs"][s] = metrics(truth.reindex(i2), p.reindex(i2))["mae"]
    mean_dem = float(truth[ok].mean())
    res["margin"] = {}
    for name in ("previous day", best):
        p = all_p[name].reindex(idx)
        tm = trailing_margin((p[ok] - truth[ok]).to_numpy())
        res["margin"][name] = {"mean_margin": float(tm["margin"].mean()), "share_of_mean_demand": float(tm["margin"].mean() / mean_dem * 100),
                               "coverage": float(tm["covered"].mean() * 100), "days": int(len(tm))}
    res["_series"] = {"truth": truth[ok], "preds": {k: v.reindex(idx)[ok] for k, v in all_p.items()}}
    return res


def table1(y: pd.Series, prov: float) -> dict:
    y2 = flag_outliers(y)
    full = y2.reindex(pd.date_range(y.index.min(), y.index.max(), freq="D"))
    return {"start": str(y.index.min().date()), "valid_days": int(full.notna().sum()), "missing_days": int(full.isna().sum()),
            "mean": float(full.mean()), "min": float(full.min()), "max": float(full.max()), "provisional_pct": prov}

"""Download ENTSOG + NASA POWER for the three zones and run the study; writes results/offtake/results.json and cached CSVs."""
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from gasbalance import offtake_study as o  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "results", "offtake")


def load_zone(name: str, z: dict, start="2022-01-01", end="2025-12-31"):
    cache = os.path.join(OUT, f"raw_{z['point']}.csv")
    if os.path.exists(cache):
        raw = pd.read_csv(cache, low_memory=False)
    else:
        raw = o.download_entsog(z, start, end)
        raw.to_csv(cache, index=False)
    y, prov = o.clean_entsog(raw, z["point"])
    tc = os.path.join(OUT, f"temp_{z['point']}.csv")
    if os.path.exists(tc):
        t = pd.read_csv(tc, index_col=0, parse_dates=True).iloc[:, 0]
    else:
        t = o.download_temperature(z["lat"], z["lon"], start, end)
        t.to_csv(tc)
    return y[(y.index >= start) & (y.index <= end)], t, prov


def main(n_boot=3000):
    os.makedirs(OUT, exist_ok=True)
    res = {}
    for name, z in o.ZONES.items():
        y, t, prov = load_zone(name, z)
        r = o.study_zone(y, t, n_boot=n_boot)
        r["table1"] = o.table1(y, prov)
        ser = r.pop("_series")
        pd.DataFrame({"truth": ser["truth"], **{k: v for k, v in ser["preds"].items()}}).to_csv(os.path.join(OUT, f"preds_{z['point']}.csv"))
        y.to_csv(os.path.join(OUT, f"series_{z['point']}.csv"))
        res[name] = r
        print(name, r["table1"]["start"], r["n_test_days"], {k: round(v["mae"], 2) for k, v in r["models"].items()})
    json.dump(res, open(os.path.join(OUT, "results.json"), "w"), indent=1)


if __name__ == "__main__":
    main()

"""Voyage V18 (2025-11-19 to 2026-01-22): ship underway temperature and salinity against BRAN at 2.5, 7.5 and 40.95 m.

    STORE_PREFIX=<source.coop prefix of the raad.virtualize stores> python v18_compare.py <dir>

<dir> holds uw_2025.csv and uw_2026.csv from extract_underway.sh. One sample every 6 hours: the underway median within
+-30 minutes, the position at the sample minute. BRAN (daily means, 0.1 degree) is read from the Bluelink Icechunk stores
at the nearest cell and the sample's day, for temp and salt at three levels and the mixed layer depth. Writes
<dir>/v18_bran_vs_underway.csv.

NCI THREDDS (where the chunks' bytes are) resets connections at 4 concurrent requests: 2, with retries, read every chunk.
"""
import os
import sys
import time

import icechunk as ic
import numpy as np
import pandas as pd
import xarray as xr
import zarr

d = sys.argv[1]
PREFIX = os.environ["STORE_PREFIX"].strip("/")
BUCKET = "us-west-2.opendata.source.coop"

uw = pd.concat([pd.read_csv(f"{d}/uw_2025.csv"), pd.read_csv(f"{d}/uw_2026.csv")])
uw["datetime"] = pd.to_datetime(uw["datetime"], format="%Y/%m/%d %H:%M:%S+00", utc=True)
uw = uw.set_index("datetime").sort_index()
uw = uw[~uw.index.duplicated()]

times = pd.date_range("2025-11-19 00:00", "2026-01-22 12:00", freq="6h", tz="UTC")
rows = []
for t in times:
    w = uw.loc[t - pd.Timedelta(minutes=30): t + pd.Timedelta(minutes=30)]
    if w.empty or w["latitude"].isna().all():
        continue
    p = w.iloc[len(w) // 2]
    rows.append({"time": t, "lat": p["latitude"], "lon": p["longitude"],
                 "uw_temp": w["sea_water_temperature"].median(), "uw_salt": w["sbe45_salinity"].median(),
                 "speed_kn": w["platform_speed_wrt_ground"].median()})
s = pd.DataFrame(rows)
print("samples", len(s), "with underway temp", s.uw_temp.notna().sum())


def open_store(var):
    storage = ic.s3_storage(bucket=BUCKET, prefix=f"{PREFIX}/bluelink/bluelink-daily-{var}/icechunk",
                            region="us-west-2", anonymous=True)
    config = ic.Repository.fetch_config(storage)
    config.max_concurrent_requests = 2
    auth = {c.url_prefix: ic.credentials.HttpAccess for c in config.virtual_chunk_containers.values()}
    repo = ic.Repository.open(storage, config=config, authorize_virtual_chunk_access=auth)
    return xr.open_zarr(repo.readonly_session("main").store, consolidated=False, chunks=None)


def read_retry(da, label, tries=5):
    for k in range(tries):
        try:
            return da.values
        except Exception:
            time.sleep(2 * (k + 1))
    failed.append(label)
    return np.full(da.shape, np.nan)


zarr.config.set({"async.concurrency": 2})
lon360 = np.mod(s["lon"].values, 360.0)
s["bran_day"] = s["time"].dt.tz_localize(None).dt.floor("D") + pd.Timedelta(hours=12)   # BRAN days are stamped 12:00
failed = []

for var, levels in (("temp", [2.5, 7.5, 40.95]), ("salt", [2.5, 7.5, 40.95]), ("mld", [None])):
    ds = open_store(var)
    da = ds[var]
    xn = [n for n in da.dims if n.startswith("x")][0]
    yn = [n for n in da.dims if n.startswith("y")][0]
    tix, xix, yix = ds.get_index("Time"), ds.get_index(xn), ds.get_index(yn)
    for lev in levels:
        t0 = time.perf_counter()
        if lev is None:
            col, sub = var, da
        else:
            ki = int(ds.get_index("st_ocean").get_indexer([lev], method="nearest")[0])
            col, sub = f"bran_{var}_{float(ds.st_ocean[ki]):g}m", da.isel(st_ocean=ki)
        out = np.full(len(s), np.nan)
        for day, g in s.groupby("bran_day"):
            ti = int(tix.get_indexer([day], method="nearest")[0])
            xi = xr.DataArray(xix.get_indexer(lon360[g.index], method="nearest"), dims="obs")
            yi = xr.DataArray(yix.get_indexer(g["lat"].values, method="nearest"), dims="obs")
            out[g.index] = read_retry(sub.isel(Time=ti, **{xn: xi, yn: yi}), f"{col} {day.date()}")
        s[col] = out
        print(f"{col}: {np.isfinite(out).sum()}/{len(out)} finite, {time.perf_counter() - t0:.0f} s", flush=True)

s.to_csv(f"{d}/v18_bran_vs_underway.csv", index=False)
print("failed reads:", len(failed), failed[:10])

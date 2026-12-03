"""Voyage V18: six more streams at the 232 samples of v18_compare.py, all from bare URLs, no account.

    STORE_PREFIX=<source.coop prefix of the raad.virtualize stores> python v18_more.py <dir>

<dir> holds v18_bran_vs_underway.csv (from v18_compare.py) and uw2_2025.csv, uw2_2026.csv (from extract_underway.sh).
Copernicus Marine ARCO Zarr (the URLs cmemsarco lists): NRT altimetry, the wave model, OSTIA NRT and the global physics
forecast at three depths. raad.virtualize Icechunk on source.coop: Bremen ASI AMSR2 sea ice (south) and ESA CCI 5-day
chlorophyll. Writes <dir>/v18_all_streams.csv and <dir>/v18_sources_log.json (time and count of values per source).

ARCO gotchas: zarr-python 3 asks for zarr.json first and the buckets answer 403 for a missing key, so open with
zarr_format=2 (an absent chunk is a 403 too, and raises); the vertical coordinate is elevation, negative down.
"""
import json
import os
import sys
import time

import icechunk as ic
import numpy as np
import pandas as pd
import pyproj
import xarray as xr
import zarr

d = sys.argv[1]
PREFIX = os.environ["STORE_PREFIX"].strip("/")
s = pd.read_csv(f"{d}/v18_bran_vs_underway.csv", parse_dates=["time"])
uw = pd.concat([pd.read_csv(f"{d}/uw2_2025.csv"), pd.read_csv(f"{d}/uw2_2026.csv")])
uw["datetime"] = pd.to_datetime(uw["datetime"], format="%Y/%m/%d %H:%M:%S+00", utc=True)
uw = uw.set_index("datetime").sort_index(); uw = uw[~uw.index.duplicated()]
ren = {"mass_concentration_of_chlorophyll_a_in_sea_water_ecoflu": "uw_chl", "surface_current_speed": "uw_cur_speed",
       "surface_current_direction_to": "uw_cur_dir", "significant_wave_height": "uw_hs"}
for col, new in ren.items():
    s[new] = [uw[col].loc[t - pd.Timedelta(minutes=30): t + pd.Timedelta(minutes=30)].median() for t in s["time"]]

t_naive = s["time"].dt.tz_localize(None)
day0 = t_naive.dt.floor("D")
log = []

def idx(index, values, method="nearest"):
    return xr.DataArray(index.get_indexer(np.asarray(values), method=method), dims="obs")

def run(label, url, fn):
    t0 = time.perf_counter()
    try:
        cols = fn()
        n = {k: int(np.isfinite(v).sum()) for k, v in cols.items()}
        for k, v in cols.items(): s[k] = v
        log.append({"source": label, "url": url, "seconds": round(time.perf_counter() - t0, 1), "finite": n, "ok": True})
    except Exception as e:
        log.append({"source": label, "url": url, "seconds": round(time.perf_counter() - t0, 1), "error": f"{type(e).__name__}: {str(e)[:200]}", "ok": False})
    print(log[-1], flush=True)

def arco(url, var, tcol, depth=None):
    ds = xr.open_zarr(url, consolidated=True, zarr_format=2, chunks=None)
    da = ds[var]
    sel = {"time": idx(ds.get_index("time"), tcol), "latitude": idx(ds.get_index("latitude"), s["lat"]),
           "longitude": idx(ds.get_index("longitude"), s["lon"])}
    if depth is not None:
        zn, zv = ("depth", depth) if "depth" in da.dims else ("elevation", -depth)   # ARCO: elevation, negative down
        sel[zn] = int(ds.get_index(zn).get_indexer([zv], method="nearest")[0])
    out = da.isel(**sel).values
    return out, ds

zarr.config.set({"async.concurrency": 8})
ARCO = "https://s3.waw3-1.cloudferro.com"
SL = f"{ARCO}/mdl-arco-geo-045/arco/SEALEVEL_GLO_PHY_L4_NRT_008_046/cmems_obs-sl_glo_phy-ssh_nrt_allsat-l4-duacs-0.125deg_P1D_202506/geoChunked.zarr"
def f_sl():
    out = {}
    for v in ("adt", "ugos", "vgos"):
        out[f"cmems_{v}"], ds = arco(SL, v, day0)
    out["cmems_geo_speed"] = np.hypot(out["cmems_ugos"], out["cmems_vgos"])
    return out
run("CMEMS altimetry NRT (currents_sea_level)", SL, f_sl)

WAV = f"{ARCO}/mdl-arco-geo-015/arco/GLOBAL_ANALYSISFORECAST_WAV_001_027/cmems_mod_glo_wav_anfc_0.083deg_PT3H-i_202411/geoChunked.zarr"
run("CMEMS wave model (waves)", WAV, lambda: {"cmems_hs": arco(WAV, "VHM0", t_naive)[0]})

OST = f"{ARCO}/mdl-arco-geo-045/arco/SST_GLO_SST_L4_NRT_OBSERVATIONS_010_001/METOFFICE-GLO-SST-L4-NRT-OBS-SST-V2/geoChunked.zarr"
def f_ost():
    v, ds = arco(OST, "analysed_sst", day0)
    u = str(ds["analysed_sst"].attrs.get("units", "")).lower()
    return {"cmems_ostia_sst": v - 273.15 if u.startswith("k") else v}
run("CMEMS OSTIA NRT (sst_ostia)", OST, f_ost)

THE = f"{ARCO}/mdl-arco-geo-012/arco/GLOBAL_ANALYSISFORECAST_PHY_001_024/cmems_mod_glo_phy-thetao_anfc_0.083deg_P1D-m_202406/geoChunked.zarr"
def f_the():
    out = {}
    for z in (0.5, 7.9, 40.3):
        v, ds = arco(THE, "thetao", day0, depth=z)
        dz = abs(float(ds.elevation.values[ds.get_index("elevation").get_indexer([-z], method="nearest")[0]]))
        out[f"cmems_thetao_{dz:.2f}m"] = v
    return out
run("CMEMS physics forecast thetao (not in the tool)", THE, f_the)

def open_ic(prefix):
    storage = ic.s3_storage(bucket="us-west-2.opendata.source.coop", prefix=prefix, region="us-west-2", anonymous=True)
    config = ic.Repository.fetch_config(storage); config.max_concurrent_requests = 2
    auth = {c.url_prefix: ic.credentials.HttpAccess for c in config.virtual_chunk_containers.values()}
    repo = ic.Repository.open(storage, config=config, authorize_virtual_chunk_access=auth)
    return xr.open_zarr(repo.readonly_session("main").store, consolidated=False, chunks=None)

ASI = f"{PREFIX}/seaice/asi-amsr2-v5.4-daily-south/icechunk"
def f_asi():
    ds = open_ic(ASI)
    x, y = pyproj.Transformer.from_crs(4326, 3412, always_xy=True).transform(s["lon"].values, s["lat"].values)
    south = s["lat"].values < -50
    ti = ds.get_index("time").get_indexer(day0[south].values, method="nearest")
    xi = ds.get_index("x").get_indexer(x[south], method="nearest"); yi = ds.get_index("y").get_indexer(y[south], method="nearest")
    out = np.full(len(s), np.nan)
    out[south] = ds["z"].isel(time=xr.DataArray(ti, dims="obs"), y=xr.DataArray(yi, dims="obs"), x=xr.DataArray(xi, dims="obs")).values
    return {"asi_ice_pct": out}
run("ASI AMSR2 sea ice (raad.virtualize, Icechunk)", "s3://us-west-2.opendata.source.coop/" + ASI, f_asi)

OC = f"{PREFIX}/oceancolour/esacci-oc-v6.0-5day-chlor_a/icechunk"
def f_oc():
    ds = open_ic(OC)
    ti = idx(ds.get_index("time"), day0, method="pad")
    return {"esacci_chl_5day": ds["chlor_a"].isel(time=ti, y=idx(ds.get_index("y"), s["lat"]), x=idx(ds.get_index("x"), s["lon"])).values}
run("ESA CCI OC v6.0 5-day chlor_a (raad.virtualize, Icechunk)", "s3://us-west-2.opendata.source.coop/" + OC, f_oc)

s.to_csv(f"{d}/v18_all_streams.csv", index=False)
json.dump(log, open(f"{d}/v18_sources_log.json", "w"), indent=1)

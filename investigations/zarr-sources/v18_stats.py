"""The numbers in issue-draft.md, from <dir>/v18_all_streams.csv (v18_more.py).

    python v18_stats.py <dir>

Bias is the counterpart minus the ship. "Stratified" is BRAN's mixed layer shallower than 41 m. The depth table uses only
samples where every model level, OSTIA and the mixed layer depth have a value, so each row has the same samples.
"""
import sys

import numpy as np
import pandas as pd

s = pd.read_csv(f"{sys.argv[1]}/v18_all_streams.csv", parse_dates=["time"])


def stats(ship, other, log=False):
    a, b = np.asarray(ship, float), np.asarray(other, float)
    m = np.isfinite(a) & np.isfinite(b)
    if log:
        m &= (a > 0) & (b > 0)
        a, b = np.log10(a), np.log10(b)
    a, b = a[m], b[m]
    d = b - a
    return (f"n {m.sum():3d}  bias {d.mean():+.2f}  rmse {np.sqrt((d ** 2).mean()):.2f}  r {np.corrcoef(a, b)[0, 1]:.3f}  "
            f"median |d| {np.median(np.abs(d)):.3f}")


LEVELS = {"BRAN 2.5 m": "bran_temp_2.5m", "BRAN 7.5 m": "bran_temp_7.5m", "BRAN 41 m": "bran_temp_40.955m",
          "Copernicus 0.5 m": "cmems_thetao_0.49m", "Copernicus 7.9 m": "cmems_thetao_7.93m",
          "Copernicus 40.3 m": "cmems_thetao_40.34m", "OSTIA": "cmems_ostia_sst"}
full = s.dropna(subset=["uw_temp", "mld", *LEVELS.values()])
print("TEMPERATURE: mean model minus ship by mixed layer, same samples in every row")
for name, sub in (("stratified, mld < 41 m", full[full.mld < 41]), ("mixed, mld >= 41 m", full[full.mld >= 41])):
    print(f"  {name} (n {len(sub)}):  " + "  ".join(f"{k} {(sub[c] - sub.uw_temp).mean():+.2f}" for k, c in LEVELS.items()))

print("\nTEMPERATURE, all samples with a value")
for k, c in LEVELS.items():
    print(f"  {k:18s} {stats(s.uw_temp, s[c])}")
print(f"  {'Copernicus 40.3 m minus BRAN 41 m':34s} {stats(s['bran_temp_40.955m'], s['cmems_thetao_40.34m'])}")

fresh_artefact = s.uw_salt < 30          # one reading of 0.37 with the ship stationary: not seawater
print("\nSALINITY, BRAN 2.5 m, without the artefact:", stats(s.uw_salt[~fresh_artefact], s["bran_salt_2.5m"][~fresh_artefact]))
ice = s.asi_ice_pct >= 15
print(f"  in ASI ice >= 15 %: {ice.sum()} samples, median ship salinity {s.uw_salt[ice].median():.2f}; "
      f"open water south of 60 S {s.uw_salt[~ice & (s.lat < -60)].median():.2f}")

hs = s.uw_hs.where(s.uw_hs > 0)          # the ship writes -9.0 for missing, and some zeros
print("\nWAVE HEIGHT, positive ship values only:", stats(hs, s.cmems_hs))
print("  ship values that are -9 or 0:", int(((s.uw_hs <= 0) & s.cmems_hs.notna()).sum()))

chl = s[s.uw_chl.notna() & s.esacci_chl_5day.notna()]
print("\nCHLOROPHYLL, ESA CCI 5-day against ECO FLU, log10:", stats(s.uw_chl, s.esacci_chl_5day, log=True))
print(f"  median ratio satellite / ship {(chl.esacci_chl_5day / chl.uw_chl.where(chl.uw_chl > 0)).median():.2f}")

print("\nCURRENT SPEED, DUACS geostrophic against the ship:", stats(s.uw_cur_speed, s.cmems_geo_speed))

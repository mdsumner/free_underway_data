## Interest check: BlueLink (BRAN) at intake depth, and context products read from public Zarr and Icechunk stores

Hi Peter,

There is a set of public, cloud-native indexes of ocean data that could be sources for `free_underway_data`:

- the Bluelink ReANalysis (BRAN) at every depth level, plus sea ice concentration and ESA CCI ocean colour, as virtual Icechunk stores on source.coop ([raad.virtualize](https://github.com/mdsumner/raad.virtualize)). They hold no copied data: each chunk is a byte range in the publisher's own file (NCI THREDDS, Bremen, NSIDC, Pawsey).
- the Copernicus Marine ARCO Zarr stores, which include the datasets four of the products already use ([cmemsarco](https://github.com/hypertidy/cmemsarco) lists their URLs).

I tried them along one Southern Ocean voyage, and before writing any code I'd like to know whether any of it is in scope for the tool.

### What I tried

Voyage V18 (2025-11-19 to 2026-01-22, Hobart, Casey, Heard Island): 232 samples every 6 hours, each source read at the ship's position (nearest cell) and the sample's day. Python with xarray, zarr and icechunk; no Copernicus account and no other credentials. The scripts, and how to run them, are on a branch of my fork: [investigations/zarr-sources](https://github.com/mdsumner/free_underway_data/tree/investigate-zarr-sources/investigations/zarr-sources).

| Source | How it was read | Time for the whole voyage |
|---|---|---|
| BRAN temperature, salinity (2.5, 7.5, 41 m) and mixed layer depth | Icechunk on source.coop; bytes from NCI THREDDS | 9 to 23 s per variable and level |
| Copernicus NRT altimetry (the `currents_sea_level` dataset) | ARCO Zarr | 16 s |
| Copernicus wave model (the `waves` dataset) | ARCO Zarr | 5 s |
| OSTIA NRT (the `sst_ostia` dataset) | ARCO Zarr | 6 s |
| Copernicus global physics forecast, `thetao` at 0.5, 7.9 and 40.3 m (not in the tool) | ARCO Zarr | 14 s |
| Bremen ASI AMSR2 3.125 km, south (the `sea_ice` source) | Icechunk; bytes from Bremen | 11 s |
| ESA CCI OC v6.0 5-day chlorophyll-a | Icechunk; bytes from COGs on Pawsey | 8 s |

### The intake depth

You mentioned the intake is at about 40 m. Against two independent models the underway temperature looks like water from the top 10 m or so. Where BRAN's mixed layer was shallower than 41 m (60 samples), model minus ship was:

| Model | about 0.5 to 2.5 m | about 7.5 to 7.9 m | about 40 m |
|---|---|---|---|
| BRAN | +0.16 °C | −0.11 °C | −0.94 °C |
| Copernicus forecast | −0.23 °C | −0.29 °C | −0.96 °C |

Where the mixed layer was deeper (91 samples) every level agreed with the ship within 0.21 °C on average. Could you check where the 40 m figure comes from? Either way, a depth-resolved product would want the depth as a setting rather than a constant.

### Possible additions, smallest first

Each would follow `docs/sops/add-a-source.md`.

1. **`bluelink`, for `history` only.** BRAN temperature, salinity and mixed layer depth at the level nearest a configured `depth_m`, nearest cell. BRAN currently ends at 2026-07-31, about four months back, so it suits `history`, not the live run. The NetCDF Subset Service on NCI THREDDS answers a point at a depth as CSV (0.2 s for one point), so this needs no new dependency: `net.get(url)` and the CSV parser as for ERDDAP.
2. **A live model at depth.** The Copernicus global physics analysis and forecast (`thetao`, `so`, daily, 1/12°) at `depth_m`, through the existing Copernicus path. It runs from 2022-06-01 to nine days ahead.
3. **The Copernicus products from ARCO Zarr.** The four datasets the tool uses are published as plain Zarr and read with xarray and zarr, without the toolbox. Whether reading them without an account fits Copernicus Marine's terms is a question for you and them. `docs/terms.md` says the account is personal, and I would keep that as it is unless they say otherwise.
4. **Longer history for sea ice and ocean colour.** ASI AMSR2 south from 2012-08-01 to five days ago, and ESA CCI chlorophyll from 1997-09 (5-day and monthly; diffuse attenuation `kd_490` is in progress). These would sit in an optional `zarr` extra (xarray, zarr, fsspec, icechunk), leaving the base install as it is.

### Gotchas, if any of this goes ahead

- zarr-python 3 asks for `zarr.json` first, and the ARCO buckets answer 403 for a key that does not exist: open them with `zarr_format=2`. A chunk that does not exist also answers 403, so zarr-python raises instead of filling (the OSTIA time axis starts in 2007, but a 2007 chunk answers 403; the tool's 2024-01-17 start for `sst_ostia` stands).
- The ARCO vertical coordinate is `elevation`, negative downward, not `depth`.
- NCI THREDDS drops connections beyond a few concurrent requests; two at a time with retries worked for every read.
- The source.coop stores are in a scratch bucket today and may move.

### Questions

1. Is depth-resolved context in scope for the tool?
2. Would an optional `zarr` extra be acceptable, or should sources stay on `requests`?
3. Which of 1 to 4, if any, would you want first? I can open a pull request for `bluelink` through the subset service, with recorded answers in `tests/golden/`.

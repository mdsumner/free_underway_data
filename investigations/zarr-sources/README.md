# Investigation: context products from public Zarr and Icechunk stores

Not part of the tool. This folder holds the scripts behind `issue-draft.md`, an interest check for the maintainer: could
the tool read BlueLink (BRAN) at the intake depth, and other context products, from public cloud-native stores? Nothing
here is imported by the tool or run by its test suite (`testpaths` is `tests` and `examples`).

## What it does

For one Southern Ocean voyage (V18, 2025-11-19 to 2026-01-22), one sample every 6 hours (232 samples), it reads the
ship's underway values and, at the ship's position, every source below. It then sets each against the ship's own sensor.

| Source | Form | Where the bytes are |
|---|---|---|
| BRAN temp, salt (2.5, 7.5, 40.95 m), mixed layer depth | Icechunk (raad.virtualize) | NCI THREDDS |
| Copernicus NRT altimetry, wave model, OSTIA NRT, global physics forecast (`thetao`, 3 depths) | ARCO Zarr (the URLs [cmemsarco](https://github.com/hypertidy/cmemsarco) lists) | Copernicus Marine |
| Bremen ASI AMSR2 3.125 km, south | Icechunk (raad.virtualize) | University of Bremen |
| ESA CCI OC v6.0 5-day chlorophyll-a | Icechunk (raad.virtualize) | COGs on Pawsey |

No account or credential is used.

## Setting up

Python 3.10 or newer with `numpy`, `pandas`, `xarray`, `zarr>=3`, `icechunk>=2`, `fsspec`, `aiohttp` and `pyproj`. GDAL
3.9 or newer (`ogr2ogr` with the Parquet driver) for the extraction step. Versions run: Python 3.12, xarray 2026.9.0,
zarr 3.2.1, icechunk 2.1.0, pyproj 3.7.2.

Two environment variables say where the data are, so that no ship or organisation name is written in this repository
(see `tests/test_scrub.py`):

| Variable | What it is |
|---|---|
| `UNDERWAY_YEAR_URL` | the URL of one year's file of the ship's underway Parquet cache, with `{year}` where the year goes |
| `STORE_PREFIX` | the path of the raad.virtualize stores in the source.coop bucket `us-west-2.opendata.source.coop`: the `public_base` of any of its `products/*/product.json`, without `https://data.source.coop/` and without the product folder |

## Running

```bash
./extract_underway.sh out               # about 85,000 one-minute rows into out/uw_*.csv and out/uw2_*.csv
python stores_probe.py                  # optional: what each store holds, metadata only
python v18_compare.py out               # BRAN, about 2 minutes: out/v18_bran_vs_underway.csv
python v18_more.py out                  # the six other sources, about 1 minute: out/v18_all_streams.csv
python v18_stats.py out                 # the numbers in issue-draft.md
```

Read times measured for the whole voyage: 9 to 23 s per BRAN variable and level (two runs), 5 to 17 s for each other source.

## What it found

The underway temperature behaves like water from the top 10 m or so, not 40 m. Where BRAN's mixed layer is shallower than
41 m (60 samples), both models' 40 m levels are about 0.95 degrees C colder than the ship, and their near-surface levels are
within 0.3 degrees C. The other streams, and the caveats, are in `issue-draft.md` and in the output of `v18_stats.py`.

Things that tripped the scripts, kept here for whoever goes on:

- zarr-python 3 asks the ARCO buckets for `zarr.json` and gets 403 (a missing key is a 403 there, not a 404): open with
  `zarr_format=2`. An absent chunk is a 403 too, and raises instead of filling.
- The ARCO vertical coordinate is `elevation`, negative downward.
- NCI THREDDS resets connections at 4 concurrent requests; 2, with retries, read every chunk.
- The ship's `significant_wave_height` writes -9.0 for missing, and some zeros.
- The source.coop stores sit in a scratch bucket and may move.

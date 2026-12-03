"""Open each raad.virtualize store this investigation uses and print its arrays, coordinates and time extent.

    STORE_PREFIX=<source.coop prefix of the raad.virtualize stores> python stores_probe.py

Metadata only: no data chunk is read. The GHRSST MUR store needs the imagecodecs_delta codec registered with zarr, so it
fails to open in a plain zarr-python install; the error is printed and the probe goes on.
"""
import os

import icechunk as ic
import xarray as xr

PREFIX = os.environ["STORE_PREFIX"].strip("/")
STORES = ["bluelink/bluelink-daily-temp", "seaice/asi-amsr2-v5.4-daily-south", "seaice/g02202-v6-daily-south",
          "oceancolour/esacci-oc-v6.0-5day-chlor_a", "oceancolour/esacci-oc-v6.0-monthly-chlor_a",
          "ghrsst/ghrsst-mur-cog-analysed_sst", "oisst/oisst-v2.1-daily"]


def open_store(prefix):
    storage = ic.s3_storage(bucket="us-west-2.opendata.source.coop", prefix=prefix, region="us-west-2", anonymous=True)
    config = ic.Repository.fetch_config(storage)
    auth = {c.url_prefix: (ic.s3_anonymous_credentials() if c.url_prefix.startswith("s3://") else ic.credentials.HttpAccess)
            for c in config.virtual_chunk_containers.values()}
    repo = ic.Repository.open(storage, config=config, authorize_virtual_chunk_access=auth)
    return xr.open_zarr(repo.readonly_session("main").store, consolidated=False, chunks=None), list(auth)


for p in STORES:
    print("=" * 20, p)
    try:
        ds, containers = open_store(f"{PREFIX}/{p}/icechunk")
    except Exception as e:
        print("could not open:", type(e).__name__, str(e)[:200])
        continue
    print("bytes from:", containers)
    for k, v in ds.data_vars.items():
        print(f"  {k} {v.dims} {v.shape} {v.dtype} chunks {v.encoding.get('chunks')} units {v.attrs.get('units', '')!r}")
    for c in ds.coords:
        v = ds[c].values
        if v.ndim == 1 and v.size:
            print(f"  {c}: {v[0]} .. {v[-1]} (n={v.size})")
    if "st_ocean" in ds.coords:
        print("  st_ocean, top 12:", [round(float(z), 2) for z in ds.st_ocean.values[:12]])

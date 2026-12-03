#!/usr/bin/env bash
# Extract one voyage's underway columns from the yearly underway Parquet files into CSV, with GDAL range reads
# (only the columns and row groups needed are fetched).
#
#   UNDERWAY_YEAR_URL='https://<host>/<path>/<name>_{year}.parquet' ./extract_underway.sh <out dir>
#
# UNDERWAY_YEAR_URL is the URL of one year's Parquet file with {year} where the year goes (see README.md).
# Writes <out dir>/uw_<year>.csv (position, temperature, salinity, speed) and <out dir>/uw2_<year>.csv (chlorophyll,
# surface current, wave height) for the window below. Needs ogr2ogr (GDAL 3.9 or newer, with the Parquet driver).
set -euo pipefail
if [ -z "${UNDERWAY_YEAR_URL:-}" ]; then
  echo "set UNDERWAY_YEAR_URL: one year's Parquet URL, with {year} in place of the year" >&2
  exit 2
fi
out=${1:?give an output folder}
mkdir -p "$out"
start='2025-11-18T00:00:00'
end='2026-01-23T00:00:00'
for y in 2025 2026; do
  src="/vsicurl/${UNDERWAY_YEAR_URL//\{year\}/$y}"
  ogr2ogr -f CSV "$out/uw_$y.csv" "$src" \
    -select datetime,latitude,longitude,sea_water_temperature,sbe45_salinity,platform_speed_wrt_ground \
    -where "datetime >= '$start' AND datetime < '$end'"
  ogr2ogr -f CSV "$out/uw2_$y.csv" "$src" \
    -select datetime,mass_concentration_of_chlorophyll_a_in_sea_water_ecoflu,surface_current_speed,surface_current_direction_to,significant_wave_height \
    -where "datetime >= '$start' AND datetime < '$end'"
done

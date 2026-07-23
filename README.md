# Change Detection — NDVI Differencing

Detects real land-cover change between two dates (deforestation, regrowth,
flooding, etc.) by comparing NDVI computed independently for a "before" and
an "after" satellite scene of the same location.

![Change Map](output/change_map.png)

## The idea

1. Compute NDVI for the "before" image.
2. Compute NDVI for the "after" image.
3. Subtract: `delta_NDVI = NDVI_after - NDVI_before`.

If a pixel's vegetation health dropped a lot, `delta_NDVI` is a large
negative number — likely deforestation, fire damage, or drought. If it
increased a lot, that's regrowth or new crops. Values near zero mean
essentially nothing changed there.

A **threshold** (default `±0.15`) separates "real change" from ordinary
noise between two dates — see the false positives section below for why
this matters.

## Project structure

```
change_detection/
├── change_detection.py       # core tool
├── generate_sample_data.py   # builds a synthetic before/after test pair
├── requirements.txt
├── sample_data/                # synthetic before/after Red+NIR bands
└── output/                     # delta-NDVI raster, change map PNG, stats JSON
```

## Usage

### 1. Try it instantly with synthetic data

```bash
pip install -r requirements.txt
python generate_sample_data.py
python change_detection.py \
    --before-red sample_data/before_red.tif --before-nir sample_data/before_nir.tif \
    --after-red  sample_data/after_red.tif  --after-nir  sample_data/after_nir.tif
```

The synthetic scene plants three known changes so you can verify the tool
actually works: a deforestation patch, a regrowth patch, and a new flood
zone. Everything else stays the same between the two dates (with light
sensor noise added, to keep it realistic).

### 2. Use real satellite data

Same Red/NIR bands as the NDVI project (Sentinel-2 Band 4 + Band 8, or
Landsat Band 4 + Band 5), just two dates of the same area instead of one:

```bash
python change_detection.py \
    --before-red 2020_B04.tif --before-nir 2020_B08.tif \
    --after-red  2024_B04.tif --after-nir  2024_B08.tif \
    --threshold 0.15
```

**Important:** both dates must be pixel-aligned (same extent, resolution,
and projection) or the comparison is meaningless. If your two scenes come
from different tiles or dates with slightly different footprints, reproject
and clip them to match first (e.g. with `gdalwarp` or `rasterio`'s
`reproject`).

## Output

- **`delta_ndvi.tif`** — georeferenced raster of NDVI change, loadable in QGIS.
- **`change_map.png`** — red = vegetation loss, green = vegetation gain,
  gray = no significant change.
- **`change_stats.json`** — percent of the scene that lost vegetation,
  gained vegetation, or stayed stable, plus mean/min/max delta-NDVI.

Example run on the synthetic scene (three planted changes: a 2,500-pixel
deforestation patch, a 2,000-pixel regrowth patch, a 1,600-pixel flood):

```
Vegetation loss:          11.03% of scene
Vegetation gain:          5.58% of scene
No significant change:    83.39% of scene
```

That 11.03% loss is the deforestation patch (6.25% of the scene) plus the
flood zone (4% of the scene) — both show up as vegetation loss, since NDVI
alone can't tell "cut down" apart from "flooded." Distinguishing those is
exactly what the classification-based approach (see "Limitations" below)
is for.

## Why a threshold, and a real caveat about water

Two satellite images of the same place, taken months or years apart, are
never perfectly identical even where nothing changed — different sun
angle, slightly different atmospheric conditions, sensor calibration
drift. Without a threshold, the tool would flag the entire image as
"changed" just from this noise.

Look closely at the change map above: the lake (top-left) shows a speckle
of false-positive red/green pixels, even though it's genuinely water in
both dates. This is a real, well-documented NDVI issue — water reflects
very little light in either band, so even tiny sensor noise becomes a
*large* relative swing in the NDVI ratio (dividing two very small, noisy
numbers is unstable). It's a good reminder that:

- Thresholds need tuning per dataset, not just left at the default
- Water bodies often need to be masked out before change detection, using
  a water index (NDWI) or a permanent water mask, rather than trusting
  NDVI differencing there
- Any real analysis should sanity-check outputs against a visual, not
  just trust the numbers

## How it works

1. Both dates' Red/NIR bands are loaded with `rasterio`.
2. NDVI is computed independently for each date.
3. The two NDVI rasters are subtracted pixel-by-pixel.
4. Each pixel is classified as loss / gain / no-change based on whether
   `|delta_NDVI|` exceeds the threshold.
5. Results are exported as a GeoTIFF, a color-mapped PNG, and a JSON
   stats summary.

## Requirements

- Python 3.9+
- `rasterio`, `numpy`, `matplotlib`

## Limitations & possible extensions

- **Can't distinguish change *types*** — a drop in NDVI could mean
  deforestation, fire, flooding, or seasonal die-back; it only tells you
  vegetation health dropped, not why. Combining with a land-cover
  classifier (classify each date separately, then compare *classes*
  rather than raw NDVI) would fix this — e.g. "vegetation → water" reads
  clearly as flooding, not deforestation.
- **No cloud masking** — clouds in either scene will register as
  dramatic, fake "change." A real pipeline should mask clouds first.
- **Two dates only** — extending this to a time series (many dates) would
  let you plot a trend line instead of a single before/after snapshot,
  and would make momentary noise easier to distinguish from a sustained
  trend.
- **No water masking** — as shown above, add an NDWI-based water mask to
  suppress the water-noise artifact before flagging changes.

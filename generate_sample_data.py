"""
generate_sample_data.py
------------------------
Creates two synthetic Red/NIR GeoTIFF scenes representing the SAME area at
two different points in time ("before" and "after"), so change_detection.py
can be tested without real satellite data.

The synthetic "after" scene introduces three realistic changes on top of the
"before" scene:

    1. Deforestation patch   -> dense vegetation becomes bare soil
    2. Regrowth patch        -> bare/sparse vegetation becomes dense vegetation
    3. New flood zone        -> land becomes water

Everything else in the scene stays the same (with a little sensor noise),
which is what lets change detection distinguish "real change" from "noise".

Output:
    sample_data/before_red.tif   sample_data/before_nir.tif
    sample_data/after_red.tif    sample_data/after_nir.tif
"""

import os
import numpy as np
import rasterio
from rasterio.transform import from_origin

OUT_DIR = "sample_data"
WIDTH, HEIGHT = 200, 200
PIXEL_SIZE = 10  # meters
ORIGIN_LON, ORIGIN_LAT = 85.30, 27.75


def base_scene(rng):
    """Same base landscape used for both dates: a vegetation gradient
    with a lake, matching the NDVI project's synthetic scene."""
    red = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    nir = np.zeros((HEIGHT, WIDTH), dtype=np.float32)

    gradient = np.linspace(0.15, 0.75, HEIGHT).reshape(-1, 1)
    gradient = np.repeat(gradient, WIDTH, axis=1)
    veg_density = np.clip(gradient + rng.normal(0, 0.05, (HEIGHT, WIDTH)), 0, 1)

    red += 0.12 - 0.05 * veg_density
    nir += 0.25 + 0.55 * veg_density

    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
    lake_mask = ((xx - 30) ** 2 / 20**2 + (yy - 30) ** 2 / 15**2) <= 1
    red[lake_mask] = 0.04 + rng.normal(0, 0.005, red[lake_mask].shape)
    nir[lake_mask] = 0.02 + rng.normal(0, 0.005, nir[lake_mask].shape)

    return red, nir, lake_mask


def add_sensor_noise(red, nir, rng, scale=0.01):
    """Small random variation to mimic different acquisition conditions
    (sun angle, atmosphere) between the two dates -- NOT real change."""
    red = red + rng.normal(0, scale, red.shape)
    nir = nir + rng.normal(0, scale, nir.shape)
    return np.clip(red, 0.01, 1.0).astype(np.float32), np.clip(nir, 0.01, 1.0).astype(np.float32)


def write_geotiff(path, array, transform, crs="EPSG:4326"):
    with rasterio.open(
        path, "w", driver="GTiff", height=array.shape[0], width=array.shape[1],
        count=1, dtype=array.dtype, crs=crs, transform=transform,
    ) as dst:
        dst.write(array, 1)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    rng = np.random.default_rng(seed=7)

    # --- BEFORE scene ---
    before_red, before_nir, lake_mask = base_scene(rng)

    # --- AFTER scene: start as a copy of "before", then apply real changes ---
    after_red = before_red.copy()
    after_nir = before_nir.copy()

    # 1. Deforestation: a dense-vegetation area becomes bare soil
    deforest_mask = (slice(100, 150), slice(40, 90))
    after_red[deforest_mask] = 0.28 + rng.normal(0, 0.01, (50, 50))
    after_nir[deforest_mask] = 0.30 + rng.normal(0, 0.01, (50, 50))

    # 2. Regrowth: a previously sparse area becomes dense vegetation
    regrowth_mask = (slice(20, 60), slice(120, 170))
    after_red[regrowth_mask] = 0.07 + rng.normal(0, 0.01, (40, 50))
    after_nir[regrowth_mask] = 0.75 + rng.normal(0, 0.02, (40, 50))

    # 3. New flood: previously dry land becomes water
    flood_mask = (slice(150, 190), slice(150, 190))
    after_red[flood_mask] = 0.04 + rng.normal(0, 0.005, (40, 40))
    after_nir[flood_mask] = 0.02 + rng.normal(0, 0.005, (40, 40))

    # Apply small sensor noise to BOTH dates (simulates realistic conditions)
    before_red, before_nir = add_sensor_noise(before_red, before_nir, rng)
    after_red, after_nir = add_sensor_noise(after_red, after_nir, rng)

    deg_per_pixel = PIXEL_SIZE / 111_320
    transform = from_origin(ORIGIN_LON, ORIGIN_LAT, deg_per_pixel, deg_per_pixel)

    write_geotiff(os.path.join(OUT_DIR, "before_red.tif"), before_red, transform)
    write_geotiff(os.path.join(OUT_DIR, "before_nir.tif"), before_nir, transform)
    write_geotiff(os.path.join(OUT_DIR, "after_red.tif"), after_red, transform)
    write_geotiff(os.path.join(OUT_DIR, "after_nir.tif"), after_nir, transform)

    print("Created synthetic before/after scenes with three planted changes:")
    print("  - Deforestation patch : rows 100-150, cols 40-90")
    print("  - Regrowth patch      : rows 20-60,  cols 120-170")
    print("  - New flood zone      : rows 150-190, cols 150-190")
    print(f"\nFiles written to {OUT_DIR}/")


if __name__ == "__main__":
    main()

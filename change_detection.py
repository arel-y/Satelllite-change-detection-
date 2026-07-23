"""
change_detection.py
---------------------
Detects land-cover change between two dates by computing NDVI for each
date and differencing the results:

    delta_NDVI = NDVI_after - NDVI_after

A large negative delta means vegetation was lost (deforestation, fire,
drought). A large positive delta means vegetation appeared or thickened
(regrowth, new crops). Values near zero mean no meaningful change --
this threshold is what filters out sensor noise between the two dates
(different sun angle, atmosphere, etc.) so we don't flag every pixel.

Outputs:
    1. A georeferenced delta-NDVI raster (GeoTIFF)
    2. A color-mapped PNG showing loss (red) / gain (green) / no change (gray)
    3. Change statistics (area lost, area gained, % of scene changed)

Usage:
    python change_detection.py --before-red sample_data/before_red.tif \\
        --before-nir sample_data/before_nir.tif \\
        --after-red sample_data/after_red.tif \\
        --after-nir sample_data/after_nir.tif
"""

import argparse
import json
import os

import numpy as np
import rasterio
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

# Delta-NDVI beyond this magnitude is considered real change, not noise.
# Sentinel-2/Landsat NDVI noise between clean, cloud-free scenes is typically
# well under this; real vegetation loss/gain is usually much larger.
CHANGE_THRESHOLD = 0.15


def compute_ndvi(red: np.ndarray, nir: np.ndarray) -> np.ndarray:
    red = red.astype(np.float32)
    nir = nir.astype(np.float32)
    denom = nir + red
    return np.where(denom == 0, 0, (nir - red) / np.where(denom == 0, 1, denom)).astype(np.float32)


def classify_change(delta: np.ndarray, threshold: float) -> dict:
    total = delta.size
    loss_mask = delta < -threshold
    gain_mask = delta > threshold
    stable_mask = ~loss_mask & ~gain_mask

    def pct(mask):
        return round(100 * int(mask.sum()) / total, 2)

    return {
        "vegetation_loss": {"pixel_count": int(loss_mask.sum()), "percent": pct(loss_mask)},
        "vegetation_gain": {"pixel_count": int(gain_mask.sum()), "percent": pct(gain_mask)},
        "no_significant_change": {"pixel_count": int(stable_mask.sum()), "percent": pct(stable_mask)},
        "_summary": {
            "threshold_used": threshold,
            "mean_delta_ndvi": round(float(np.mean(delta)), 4),
            "max_loss": round(float(np.min(delta)), 4),
            "max_gain": round(float(np.max(delta)), 4),
            "total_pixels": int(total),
        },
    }


def save_raster(array: np.ndarray, ref_profile: dict, out_path: str):
    profile = ref_profile.copy()
    profile.update(dtype=rasterio.float32, count=1, nodata=None)
    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(array, 1)


def save_visualization(delta: np.ndarray, threshold: float, out_path: str):
    colors = [
        (0.75, 0.10, 0.10),  # strong loss -> red
        (0.95, 0.70, 0.70),  # mild loss -> light red
        (0.85, 0.85, 0.85),  # no change -> gray
        (0.70, 0.90, 0.70),  # mild gain -> light green
        (0.05, 0.55, 0.05),  # strong gain -> green
    ]
    cmap = LinearSegmentedColormap.from_list("change_ramp", colors)

    fig, axes = plt.subplots(1, 1, figsize=(8, 7))
    im = axes.imshow(delta, cmap=cmap, vmin=-0.5, vmax=0.5)
    axes.set_title(f"Vegetation Change Map (delta-NDVI, threshold = ±{threshold})")
    axes.axis("off")
    cbar = fig.colorbar(im, ax=axes, fraction=0.046, pad=0.04)
    cbar.set_label("delta NDVI  (after - before)")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def load_band(path):
    with rasterio.open(path) as src:
        return src.read(1), src.profile


def main():
    parser = argparse.ArgumentParser(description="Detect land-cover change between two dates via NDVI differencing")
    parser.add_argument("--before-red", required=True)
    parser.add_argument("--before-nir", required=True)
    parser.add_argument("--after-red", required=True)
    parser.add_argument("--after-nir", required=True)
    parser.add_argument("--threshold", type=float, default=CHANGE_THRESHOLD,
                         help="Minimum |delta NDVI| to count as real change (default 0.15)")
    parser.add_argument("--output-dir", default="output")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    before_red, profile = load_band(args.before_red)
    before_nir, _ = load_band(args.before_nir)
    after_red, _ = load_band(args.after_red)
    after_nir, _ = load_band(args.after_nir)

    if before_red.shape != after_red.shape:
        raise ValueError("Before and after images must be the same size and aligned pixel-for-pixel.")

    ndvi_before = compute_ndvi(before_red, before_nir)
    ndvi_after = compute_ndvi(after_red, after_nir)
    delta = ndvi_after - ndvi_before

    stats = classify_change(delta, args.threshold)

    raster_path = os.path.join(args.output_dir, "delta_ndvi.tif")
    png_path = os.path.join(args.output_dir, "change_map.png")
    stats_path = os.path.join(args.output_dir, "change_stats.json")

    save_raster(delta, profile, raster_path)
    save_visualization(delta, args.threshold, png_path)
    with open(stats_path, "w") as f:
        json.dump(stats, f, indent=2)

    print("Change detection complete.\n")
    print(f"Vegetation loss:          {stats['vegetation_loss']['percent']}% of scene")
    print(f"Vegetation gain:          {stats['vegetation_gain']['percent']}% of scene")
    print(f"No significant change:    {stats['no_significant_change']['percent']}% of scene")
    print(f"\nOutputs written to: {args.output_dir}/")
    print(f"  - {raster_path}")
    print(f"  - {png_path}")
    print(f"  - {stats_path}")


if __name__ == "__main__":
    main()

"""puppet_key - turn images on a flat key colour (green or magenta) into transparent PNGs.

Uses only numpy and Pillow.

Used through `characteranimator puppet key INPUT OUTPUT [--key auto|green|magenta]`.
    INPUT   an image file or a folder of images (.jfif .jpg .jpeg .png .webp)
    OUTPUT  an output file (for one image) or an output folder (created if missing)

What it does per image
    1. Measures the key colour from a border strip of that image (each image can differ).
    2. Builds an alpha matte from "key dominance" with a soft edge.
    3. Removes tiny opaque islands in the background and tiny holes in the body.
    4. De-spills: removes key colour from edge pixels.
    5. Removes small bright specks on the silhouette (teeth and eye glow, far from the edge, stay).
    6. Pulls remaining light pixels on the soft rim toward the body colour.
    7. Writes an RGBA PNG; fully transparent pixels get RGB 0.
"""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

EXTENSIONS = {".jfif", ".jpg", ".jpeg", ".png", ".webp"}
BORDER_PIXELS = 30
MINIMUM_BODY_AREA = 400
SPECK_MAXIMUM_AREA = 120
SPECK_DISTANCE_FROM_EDGE = 26
RING_WIDTH = 5  # pixels around a speck that it is compared with
AREA_MARGIN = 2 * BORDER_PIXELS
HARD_EDGE = 0.45  # share of the key strength from which a pixel is surely background
WEAKEST_KEY = 60  # how much the key colour must stand out along the border


# ------------------------------------ small image-processing helpers (numpy only)


def gaussian_kernel(sigma):
    """Offsets in pixels, and the share of each."""
    radius = max(1, int(3 * sigma + 0.5))
    offsets = np.arange(-radius, radius + 1)
    shares = np.exp(-(offsets**2) / (2 * sigma**2))
    return offsets, shares / shares.sum()


def gaussian_blur(array, sigma):
    """Separable Gaussian blur on a 2-D or 3-D (H, W, C) float array, edges replicated."""
    offsets, kernel = gaussian_kernel(sigma)
    radius = int(offsets[-1])
    result = array.astype(np.float32)
    for axis in (0, 1):
        padding = [(0, 0)] * result.ndim
        padding[axis] = (radius, radius)
        padded = np.pad(result, padding, mode="edge")
        accumulated = np.zeros_like(result)
        length = result.shape[axis]
        for index, weight in enumerate(kernel):
            slicer = [slice(None)] * result.ndim
            slicer[axis] = slice(index, index + length)
            accumulated += weight * padded[tuple(slicer)]
        result = accumulated
    return result


def shifted(mask, delta_row, delta_column):
    """Mask moved by (delta_row, delta_column); pixels moved in from outside are False."""
    out = np.zeros_like(mask)
    height, width = mask.shape
    source_rows = slice(max(0, -delta_row), min(height, height - delta_row))
    target_rows = slice(max(0, delta_row), min(height, height + delta_row))
    source_columns = slice(max(0, -delta_column), min(width, width - delta_column))
    target_columns = slice(max(0, delta_column), min(width, width + delta_column))
    out[target_rows, target_columns] = mask[source_rows, source_columns]
    return out


def dilate(mask, iterations):
    result = mask.copy()
    for _ in range(iterations):
        grown = result.copy()
        for delta_row, delta_column in (
            (-1, 0),
            (1, 0),
            (0, -1),
            (0, 1),
            (-1, -1),
            (-1, 1),
            (1, -1),
            (1, 1),
        ):
            grown |= shifted(result, delta_row, delta_column)
        result = grown
    return result


def distance_inside(mask, limit):
    """City-block distance from the outside, measured inside the mask, capped at limit + 1.

    The image edge counts as outside.
    """
    distance = np.zeros(mask.shape, dtype=np.float32)
    current = mask.copy()
    for step in range(1, limit + 2):
        distance[current] = step
        eroded = current.copy()
        for delta_row, delta_column in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            eroded &= shifted(current, delta_row, delta_column)
        current = eroded
        if not current.any():
            break
    return distance


def label_components(mask, eight_connected=False):
    """Connected-component labelling via row runs and union-find. Returns (labels, count)."""
    height, width = mask.shape
    labels = np.zeros((height, width), dtype=np.int32)
    parent = [0]

    def find(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(first, second):
        first, second = find(first), find(second)
        if first != second:
            parent[max(first, second)] = min(first, second)

    previous_runs = []
    for row in range(height):
        line = mask[row]
        padded = np.concatenate(([False], line, [False]))
        change = np.flatnonzero(padded[1:] != padded[:-1])
        starts, ends = change[0::2], change[1::2]
        current_runs = []
        for start, end in zip(starts, ends, strict=True):
            parent.append(len(parent))
            identifier = len(parent) - 1
            lo, hi = (start - 1, end + 1) if eight_connected else (start, end)
            for previous_start, previous_end, previous_id in previous_runs:
                if previous_start < hi and lo < previous_end:
                    union(identifier, previous_id)
            current_runs.append((start, end, identifier))
            labels[row, start:end] = identifier
        previous_runs = current_runs
    roots = np.array([find(i) for i in range(len(parent))], dtype=np.int32)
    unique = np.unique(roots[1:]) if len(roots) > 1 else np.array([], dtype=np.int32)
    remap = np.zeros(len(parent), dtype=np.int32)
    remap[unique] = np.arange(1, len(unique) + 1)
    labels = remap[roots[labels]] * (labels > 0)
    return labels, len(unique)


def fill_masked(rgb, hole, iterations=6, sigma=2.0):
    """Fill pixels in `hole` from surrounding valid pixels (normalised blur, repeated)."""
    rows, columns = np.nonzero(hole)
    valid = (~hole).astype(np.float32)
    result = rgb.copy()
    kernel = list(zip(*gaussian_kernel(sigma), strict=True))
    for _ in range(iterations):
        weight = np.zeros(len(rows))
        colour = np.zeros((len(rows), rgb.shape[2]))
        for down, row_share in kernel:
            row = np.clip(rows + down, 0, hole.shape[0] - 1)
            for across, column_share in kernel:
                column = np.clip(columns + across, 0, hole.shape[1] - 1)
                share = row_share * column_share * valid[row, column]
                weight += share
                colour += share[:, None] * result[row, column]
        result[rows, columns] = colour / np.maximum(weight, 1e-4)[:, None]
        filled = weight > 1e-3
        valid[rows[filled], columns[filled]] = 1
    return result


# ---------------------------------------------------------------- key colours


def key_dominance(rgb, key):
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    if key == "green":
        return green - np.maximum(red, blue)
    return np.minimum(red, blue) - green  # magenta


def detect_key(rgb):
    strip = np.concatenate(
        [
            rgb[:BORDER_PIXELS].reshape(-1, 3),
            rgb[-BORDER_PIXELS:].reshape(-1, 3),
            rgb[:, :BORDER_PIXELS].reshape(-1, 3),
            rgb[:, -BORDER_PIXELS:].reshape(-1, 3),
        ]
    )
    median = np.median(strip, axis=0)
    green_score = median[1] - max(median[0], median[2])
    magenta_score = min(median[0], median[2]) - median[1]
    return "green" if green_score >= magenta_score else "magenta"


def despill(rgb, key):
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    if key == "green":
        return np.stack([red, np.minimum(green, np.maximum(red, blue) + 4), blue], -1)
    limit = green + 4
    return np.stack([np.minimum(red, limit), green, np.minimum(blue, limit)], -1)


def border_strength(dominance):
    """How strongly the key colour stands out along the image border."""
    strip = np.concatenate(
        [
            dominance[:BORDER_PIXELS].ravel(),
            dominance[-BORDER_PIXELS:].ravel(),
            dominance[:, :BORDER_PIXELS].ravel(),
            dominance[:, -BORDER_PIXELS:].ravel(),
        ]
    )
    return float(np.median(strip))


def has_flat_background(rgb):
    """Can the background of this picture be removed?"""
    return border_strength(key_dominance(rgb, detect_key(rgb))) >= WEAKEST_KEY


# ---------------------------------------------------------------- the keyer


def key_image(path, key="auto"):
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
    return key_pixels(rgb, Path(path).name, key)


def figure_area(rgb):
    """Rows and columns that hold the figure, with enough background around it to be keyed.

    Keying only this area gives the same edges and takes a fraction of the time.
    """
    dominance = key_dominance(rgb, detect_key(rgb))
    figure = dominance < HARD_EDGE * border_strength(dominance)
    if not figure.any():
        return slice(None), slice(None)
    return tuple(
        slice(max(int(line[0]) - AREA_MARGIN, 0), int(line[-1]) + 1 + AREA_MARGIN)
        for line in (np.flatnonzero(figure.any(axis)) for axis in (1, 0))
    )


def key_pixels(rgb, name, key="auto"):
    """The same for an image already in memory (float32 RGB). `name` is used in messages."""
    if key == "auto":
        key = detect_key(rgb)
    height, width = rgb.shape[:2]
    dominance = key_dominance(rgb, key)
    background_dominance = border_strength(dominance)
    if background_dominance < WEAKEST_KEY:
        raise ValueError(
            f"{name}: border is not a flat {key} key colour "
            f"(dominance {background_dominance:.0f}, expected about 200)"
        )
    alpha = _without_islands(_matte(dominance, background_dominance))
    on_edge = (alpha < 0.999) | (dominance > 0)
    rgb = np.where(on_edge[..., None], despill(rgb, key), rgb)

    distance = distance_inside(alpha > 0.5, SPECK_DISTANCE_FROM_EDGE)
    specks = dilate(_bright_specks(rgb, alpha, distance), 2)
    if specks.any():
        rgb = np.where(specks[..., None], fill_masked(rgb, specks), rgb)
        alpha = np.where(specks & (distance <= 1.5), 0, alpha)
    rgb = _with_calm_rim(rgb, alpha)

    out = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), (alpha * 255 + 0.5).astype(np.uint8)])
    out[out[..., 3] == 0, :3] = 0
    return out, {
        "key": key,
        "background_dominance": round(background_dominance, 1),
        "size": f"{width}x{height}",
        "specks": int(label_components(specks)[1]),
    }


def _matte(dominance, background_dominance):
    """How solid each pixel is, from 0 to 1, with a soft edge."""
    hard = HARD_EDGE * background_dominance
    soft = 0.04 * background_dominance
    alpha = gaussian_blur(np.clip((hard - dominance) / (hard - soft), 0, 1), 0.6)
    return np.where(dominance >= hard, 0, alpha)


def _without_islands(alpha):
    """Removes solid parts that are too small to belong to the figure."""
    labels, count = label_components(alpha > 0.5)
    if not count:
        return alpha
    is_large = np.bincount(labels.ravel(), minlength=count + 1) >= MINIMUM_BODY_AREA
    is_large[0] = False  # the background
    keep = is_large[labels]
    return np.where(keep | (dilate(keep, 2) & (alpha > 0)), alpha, 0)


def _bright_specks(rgb, alpha, distance):
    """Small spots near the outline that are much brighter than the figure around them."""
    maximum, minimum = rgb.max(2), rgb.min(2)
    saturation = (maximum - minimum) / np.maximum(maximum, 1)
    luminance = rgb.mean(2)
    near = (distance > 0) & (distance <= SPECK_DISTANCE_FROM_EDGE) & (alpha > 0.05)
    candidates = near & (saturation < 0.5) & (luminance > 100)
    around = (alpha > 0.98) & ~candidates
    labels, _ = label_components(candidates, eight_connected=True)
    specks = np.zeros_like(candidates)
    for number, window in _small_spots(labels):
        spot = labels[window] == number
        ring = dilate(spot, RING_WIDTH) & ~dilate(spot, 2) & around[window]
        if ring.sum() >= 8 and _stands_out(luminance[window], spot, ring):
            specks[window] |= spot
    return specks


def _small_spots(labels):
    """The number of each small spot, and the part of the picture with it and its surroundings."""
    rows, columns = np.nonzero(labels)
    numbers = labels[rows, columns]
    order = np.argsort(numbers, kind="stable")
    ends = np.cumsum(np.bincount(numbers)[1:])
    for number, pixels in enumerate(np.split(order, ends[:-1]), start=1):
        if 0 < len(pixels) <= SPECK_MAXIMUM_AREA:
            yield (
                number,
                tuple(
                    slice(max(int(line.min()) - RING_WIDTH, 0), int(line.max()) + 1 + RING_WIDTH)
                    for line in (rows[pixels], columns[pixels])
                ),
            )


def _stands_out(luminance, spot, ring):
    peak = float(luminance[spot].max())
    contrast = float(luminance[spot].mean() - luminance[ring].mean())
    return (peak >= 170 and contrast > 45) or (peak >= 110 and contrast > 70 and spot.sum() <= 30)


def _with_calm_rim(rgb, alpha):
    """Pulls light pixels on the soft outline toward the colour of the figure beside them."""
    rim = (alpha > 0.02) & (alpha < 0.98)
    solid = alpha > 0.98
    colour = gaussian_blur(np.where(solid[..., None], rgb, 0), 3)
    weight = gaussian_blur(solid.astype(np.float32), 3)[..., None]
    colour = colour / np.maximum(weight, 1e-3)
    pull = rim & (rgb.mean(2) > colour.mean(2) + 35)
    return np.where(pull[..., None], 0.35 * rgb + 0.65 * colour, rgb)


@dataclass
class KeyReport:
    keyed: int = 0
    skipped: int = 0
    failures: int = 0
    sizes: set = field(default_factory=set)

    @property
    def sizes_differ(self) -> bool:
        return len(self.sizes) > 1


def key_folder(source, output, key="auto", overwrite=False, log=print):
    """Key one image, or every image in a folder, into transparent PNGs in `output`."""
    source, output = Path(source), Path(output)
    if source.is_dir():
        files = sorted(p for p in source.iterdir() if p.suffix.lower() in EXTENSIONS)
        output.mkdir(parents=True, exist_ok=True)
        targets = [(f, output / (f.stem + ".png")) for f in files]
    else:
        target = output / (source.stem + ".png") if output.is_dir() else output
        targets = [(source, target)]
    report = KeyReport()
    for image_path, target in targets:
        if target.exists() and not overwrite:
            log(f"skip (exists): {target.name}")
            report.skipped += 1
            continue
        try:
            image, info = key_image(image_path, key)
        except ValueError as problem:
            log(f"FAILED  {problem}")
            report.failures += 1
            continue
        Image.fromarray(image, "RGBA").save(target)
        report.sizes.add(info["size"])
        report.keyed += 1
        log(f"ok  {image_path.name} -> {target.name}  {info}")
    return report

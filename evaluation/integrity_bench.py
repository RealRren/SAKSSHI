"""Benchmark pHash reuse detection at every threshold 0..20 (SPEC-006).

For each source image this makes an exact copy, a 50% resize, 10% and 25%
crops, a JPEG q=50 copy, a +20% brightness copy and a re-filmed simulation
(perspective 5 degrees plus mild blur). Negatives are every pair of different
sources.

    python evaluation/integrity_bench.py
    python evaluation/integrity_bench.py --images data/private/frames

Without `--images` it generates 30 synthetic images (seeded shapes and
textures) so the benchmark is reproducible offline. Images passed with
`--images` are read only and never copied into the repository.
"""

from __future__ import annotations

import argparse
import io
import math
import random
import time
from itertools import combinations
from pathlib import Path

import imagehash
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

VARIANTS = (
    "exact",
    "resize_50",
    "crop_10",
    "crop_25",
    "jpeg_50",
    "bright_20",
    "refilm",
)
THRESHOLDS = tuple(range(0, 21))
DEFAULT_SOURCES = 30
SIZE = 256


def synthetic_source(seed: int) -> Image.Image:
    """Seeded shapes and textures: reproducible, and unremarkable to pHash."""
    rng = random.Random(seed)
    image = Image.new("RGB", (SIZE, SIZE), (rng.randrange(200, 256),) * 3)
    draw = ImageDraw.Draw(image)
    for _ in range(rng.randrange(4, 9)):
        x, y = rng.randrange(0, SIZE - 40), rng.randrange(0, SIZE - 40)
        w, h = rng.randrange(20, 110), rng.randrange(20, 110)
        box = [x, y, x + w, y + h]
        shape = rng.choice(("rect", "ellipse"))
        fill = (rng.randrange(256), rng.randrange(256), rng.randrange(256))
        if shape == "rect":
            draw.rectangle(box, fill=fill, outline=(0, 0, 0), width=2)
        else:
            draw.ellipse(box, fill=fill, outline=(0, 0, 0), width=2)
    for _ in range(rng.randrange(10, 30)):
        x, y = rng.randrange(SIZE), rng.randrange(SIZE)
        draw.line(
            [x, y, x + rng.randrange(-40, 40), y + rng.randrange(-40, 40)],
            fill=(rng.randrange(256),) * 3,
            width=rng.randrange(1, 3),
        )
    return image


def load_sources(folder: Path | None, count: int) -> list[Image.Image]:
    if folder is None:
        return [synthetic_source(seed) for seed in range(count)]
    files = sorted(
        path
        for path in folder.iterdir()
        if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    )[:count]
    images: list[Image.Image] = []
    for path in files:
        with Image.open(path) as handle:
            images.append(handle.convert("RGB").resize((SIZE, SIZE)))
    if not images:
        raise SystemExit(f"no images found in {folder}")
    return images


def resize(image: Image.Image) -> Image.Image:
    return image.resize((SIZE // 2, SIZE // 2), Image.Resampling.LANCZOS)


def crop(image: Image.Image, fraction: float) -> Image.Image:
    margin = int(SIZE * fraction)
    cropped = image.crop((margin, margin, SIZE - margin, SIZE - margin))
    return cropped.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def jpeg(image: Image.Image, quality: int) -> Image.Image:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=quality)
    buffer.seek(0)
    with Image.open(buffer) as handle:
        return handle.convert("RGB")


def brightness(image: Image.Image, factor: float) -> Image.Image:
    return ImageEnhance.Brightness(image).enhance(factor)


def refilm(image: Image.Image) -> Image.Image:
    """Perspective ~5 degrees plus mild blur: a photo of a screen."""
    offset = int(math.tan(math.radians(5)) * SIZE)
    quad = (0, offset, 0, SIZE - offset, SIZE, SIZE, offset, 0)
    warped = image.transform((SIZE, SIZE), Image.Transform.QUAD, quad, Image.Resampling.BICUBIC)
    return warped.filter(ImageFilter.GaussianBlur(radius=0.8))


def variants(image: Image.Image) -> dict[str, Image.Image]:
    return {
        "exact": image.copy(),
        "resize_50": resize(image),
        "crop_10": crop(image, 0.10),
        "crop_25": crop(image, 0.25),
        "jpeg_50": jpeg(image, 50),
        "bright_20": brightness(image, 1.20),
        "refilm": refilm(image),
    }


def distance(left: Image.Image, right: Image.Image) -> int:
    return int(imagehash.phash(left) - imagehash.phash(right))


def benchmark(sources: list[Image.Image]) -> tuple[dict[str, list[bool]], list[int]]:
    """Per-variant distances (are they within T?) and negative-pair distances."""
    positives: dict[str, list[int]] = {name: [] for name in VARIANTS}
    for index, source in enumerate(sources):
        for name, variant in variants(source).items():
            positives[name].append(distance(source, variant))

    negatives: list[int] = []
    for left, right in combinations(range(len(sources)), 2):
        negatives.append(distance(sources[left], sources[right]))
    return positives, negatives


def table(positives: dict[str, list[int]], negatives: list[int]) -> str:
    header = ["T"]
    header.extend(VARIANTS)
    header.append("false alarms")
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    for threshold in THRESHOLDS:
        cells = [str(threshold)]
        for name in VARIANTS:
            detected = sum(1 for value in positives[name] if value <= threshold)
            cells.append(f"{detected / len(positives[name]):.0%}")
        false_alarms = sum(1 for value in negatives if value <= threshold)
        cells.append(f"{false_alarms / len(negatives):.1%}")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path, default=None)
    parser.add_argument("--sources", type=int, default=DEFAULT_SOURCES)
    args = parser.parse_args()

    started = time.perf_counter()
    sources = load_sources(args.images, args.sources)
    positives, negatives = benchmark(sources)
    elapsed = time.perf_counter() - started

    print(f"# sources: {len(sources)}")
    print(f"# negative pairs: {len(negatives)}")
    print(f"# elapsed: {elapsed:.1f} s")
    print()
    print(table(positives, negatives))
    print()
    print("median distances per variant:")
    for name in VARIANTS:
        values = sorted(positives[name])
        middle = values[len(values) // 2]
        print(f"  {name:12s} median {middle:2d}  max {max(values):2d}")


if __name__ == "__main__":
    main()

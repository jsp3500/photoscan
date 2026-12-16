"""Génération d'une image de plateau simulée pour le mode démo (sans scanner)."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

# Photos simulées : (largeur, hauteur, couleur, angle, position x, y)
PHOTOS = [
    (760, 560, (196, 148, 96), -4, 120, 90),
    (620, 880, (96, 132, 178), 3, 980, 60),
    (820, 620, (120, 168, 116), -2, 1700, 120),
    (700, 700, (178, 112, 108), 5, 260, 1080),
    (900, 640, (150, 140, 190), -6, 1050, 1120),
]

CANVAS = (3200, 2200)


def generate_demo_scan(path: str | Path, width: int = CANVAS[0], height: int = CANVAS[1]) -> Image.Image:
    """Fabrique une image ressemblant à un scan de plateau avec plusieurs photos."""
    rng = np.random.default_rng(42)
    canvas = np.full((height, width, 3), 246, dtype=np.uint8)
    canvas += rng.integers(-6, 7, canvas.shape, dtype=np.int16).astype(np.uint8)

    for pw, ph, color, angle, x, y in PHOTOS:
        sx = width / CANVAS[0]
        sy = height / CANVAS[1]
        pw, ph = int(pw * sx), int(ph * sy)
        x, y = int(x * sx), int(y * sy)
        photo = np.full((ph, pw, 3), color, dtype=np.uint8)
        for _ in range(6):
            rx = rng.integers(0, pw - 80)
            ry = rng.integers(0, ph - 80)
            rw = int(rng.integers(80, 240))
            rh = int(rng.integers(80, 200))
            shade = rng.integers(-45, 45, size=3)
            photo[ry:ry + rh, rx:rx + rw] = np.clip(
                photo[ry:ry + rh, rx:rx + rw].astype(int) + shade, 0, 255
            ).astype(np.uint8)
        photo = cv2.GaussianBlur(photo, (31, 31), 0)
        white = int(np.median(canvas))
        bordered = cv2.copyMakeBorder(
            photo, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=(white, white, white)
        )
        rot = cv2.getRotationMatrix2D(
            (bordered.shape[1] / 2, bordered.shape[0] / 2), angle, 1.0
        )
        rotated = cv2.warpAffine(
            bordered, rot, (bordered.shape[1], bordered.shape[0]),
            flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255),
        )
        rh, rw = rotated.shape[:2]
        region = canvas[y:y + rh, x:x + rw]
        if region.shape[:2] != (rh, rw):
            rh = min(rh, region.shape[0])
            rw = min(rw, region.shape[1])
            region = region[:rh, :rw]
            rotated = rotated[:rh, :rw]
        mask = rotated.min(axis=2) < 250
        region[mask] = rotated[mask]
        canvas[y:y + rh, x:x + rw] = region

    canvas = cv2.GaussianBlur(canvas, (3, 3), 0)
    image = Image.fromarray(canvas)
    image.save(path, quality=92)
    return image


def default_demo_path() -> Path:
    path = Path(__file__).resolve().parent.parent / "assets" / "demo_scan.jpg"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        generate_demo_scan(path)
    return path

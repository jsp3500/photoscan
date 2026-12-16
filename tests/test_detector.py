"""Tests de la détection et de la séparation des photos."""
from __future__ import annotations

import cv2
import numpy as np
import pytest
from PIL import Image

from photoscan.demo import generate_demo_scan
from photoscan.detector import detect_photos

EXPECTED_PHOTOS = 5


@pytest.fixture(scope="module")
def demo_scan(tmp_path_factory) -> Image.Image:
    path = tmp_path_factory.mktemp("demo") / "demo_scan.jpg"
    return generate_demo_scan(path)


def test_detects_all_photos(demo_scan):
    detections = detect_photos(demo_scan)
    assert len(detections) == EXPECTED_PHOTOS


def test_detections_are_reasonably_sized(demo_scan):
    detections = detect_photos(demo_scan)
    w, h = demo_scan.size
    for det in detections:
        dw, dh = det.image.size
        assert dw >= 100 and dh >= 100
        assert dw < w and dh < h
        ratio = max(dw, dh) / min(dw, dh)
        assert 0.2 < ratio < 5


def test_detections_do_not_overlap(demo_scan):
    boxes = [d.bbox for d in detect_photos(demo_scan)]
    for i, (x1, y1, w1, h1) in enumerate(boxes):
        for x2, y2, w2, h2 in boxes[i + 1:]:
            overlap_x = max(0, min(x1 + w1, x2 + w2) - max(x1, x2))
            overlap_y = max(0, min(y1 + h1, y2 + h2) - max(y1, y2))
            assert overlap_x * overlap_y == 0


def test_reading_order(demo_scan):
    detections = detect_photos(demo_scan)
    top_row = [d for d in detections if d.bbox[1] < 900]
    bottom_row = [d for d in detections if d.bbox[1] >= 900]
    assert len(top_row) == 3 and len(bottom_row) == 2
    assert top_row == sorted(top_row, key=lambda d: d.bbox[0])
    assert bottom_row == sorted(bottom_row, key=lambda d: d.bbox[0])
    assert top_row[0].bbox[1] < bottom_row[-1].bbox[1]


def test_detects_on_dark_background():
    """Photos posées sur fond noir (couvercle fermé) : polarité inversée."""
    canvas = np.zeros((1600, 1600, 3), dtype=np.uint8)
    for x, y, size in [(120, 120, 500), (900, 700, 400)]:
        color = tuple(int(c) for c in np.random.default_rng(x).integers(60, 200, 3))
        cv2.rectangle(canvas, (x, y), (x + size, y + size), color, -1)
    scan = Image.fromarray(canvas)
    detections = detect_photos(scan)
    assert len(detections) == 2

"""Tests du backend scanner (mode fichier) et de la session."""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from photoscan.models import ScanSession
from photoscan.scanner import FileBackend, ScanError


def test_file_backend_loads_image(tmp_path: Path):
    path = tmp_path / "scan.png"
    Image.new("RGB", (300, 200), (240, 240, 240)).save(path)
    image = FileBackend(path).scan(dpi=300)
    assert image.size == (300, 200)
    assert image.mode == "RGB"


def test_file_backend_missing_file(tmp_path: Path):
    with pytest.raises(ScanError):
        FileBackend(tmp_path / "absent.png").scan()


def test_session_to_array():
    session = ScanSession()
    assert session.to_array() is None
    session.scan_image = Image.new("RGB", (10, 8), (255, 0, 0))
    array = session.to_array()
    assert array is not None
    assert array.shape == (8, 10, 3)

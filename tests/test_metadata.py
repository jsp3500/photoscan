"""Tests du nommage des fichiers, de l'export et des métadonnées."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from PIL import Image

from photoscan.metadata import (
    ExportFormat,
    ExportSettings,
    TiffCompression,
    export_photo,
    exiftool_available,
)
from photoscan.models import Photo, PhotoMetadata, sanitize_filename


def make_photo(size: tuple[int, int] = (200, 150), title: str = "") -> Photo:
    image = Image.new("RGB", size, (120, 140, 160))
    return Photo(image=image, metadata=PhotoMetadata(title=title))


class TestSanitize:
    def test_strips_forbidden_chars(self):
        assert sanitize_filename("Été à Paris! *facultatif*") == "Ete-a-Paris-facultatif"

    def test_empty_returns_empty(self):
        assert sanitize_filename("///") == ""


class TestNaming:
    def test_pattern_with_tokens(self):
        photo = make_photo(title="Vacances Été 68")
        photo.metadata.date_taken = date(1968, 7, 21)
        name = photo.build_filename("{date}_{titre}", 0)
        assert name == "1968-07-21-Vacances-Ete-68"

    def test_fallback_numbering(self):
        photo = make_photo()
        assert photo.build_filename("{date}_{titre}", 2) == "photo-003"

    def test_index_token(self):
        photo = make_photo(title="A")
        assert photo.build_filename("{n}", 0) == "001"


class TestExport:
    @pytest.mark.parametrize("fmt", list(ExportFormat))
    def test_export_each_format(self, tmp_path, fmt):
        photo = make_photo(title="Test Export")
        photo.metadata.date_taken = date(2020, 1, 2)
        settings = ExportSettings(fmt=fmt, write_metadata=False)
        if fmt is ExportFormat.TIFF:
            settings.tiff_compression = TiffCompression.LZW
        path, warnings = export_photo(photo, tmp_path, settings, 0)
        assert path.exists()
        assert path.suffix == fmt.value[1]
        assert warnings == []
        with Image.open(path) as saved:
            assert saved.size == (200, 150)

    def test_export_all_formats_lossless_identical_pixels(self, tmp_path):
        photo = make_photo((100, 80))
        tiff_path, _ = export_photo(
            photo, tmp_path,
            ExportSettings(fmt=ExportFormat.TIFF, tiff_compression=TiffCompression.NONE), 0,
        )
        png_path, _ = export_photo(
            photo, tmp_path, ExportSettings(fmt=ExportFormat.PNG), 1,
        )
        with Image.open(tiff_path) as a, Image.open(png_path) as b:
            assert a.tobytes() == b.tobytes()

    def test_collision_gets_suffix(self, tmp_path):
        photo = make_photo(title="Same")
        settings = ExportSettings(fmt=ExportFormat.PNG, filename_pattern="{titre}")
        first, _ = export_photo(photo, tmp_path, settings, 0)
        second, _ = export_photo(photo, tmp_path, settings, 0)
        assert first != second
        assert both_exist(first, second)


def both_exist(*paths: Path) -> bool:
    return all(p.exists() for p in paths)


@pytest.mark.skipif(not exiftool_available(), reason="exiftool non installé")
class TestExifMetadata:
    def test_metadata_written(self, tmp_path):
        import subprocess

        photo = make_photo(title="Mariage 1954")
        photo.metadata.description = "Photo de mariage"
        photo.metadata.date_taken = date(1954, 6, 12)
        photo.metadata.people = ["Marie", "Paul"]
        photo.metadata.place = "Église Saint-Louis"
        path, warnings = export_photo(
            photo, tmp_path, ExportSettings(fmt=ExportFormat.JPEG), 0
        )
        assert warnings == []
        result = subprocess.run(
            ["exiftool", "-j", str(path)], capture_output=True, check=True
        )
        import json

        tags = json.loads(result.stdout)[0]
        assert tags.get("Title") == "Mariage 1954"
        assert tags.get("ImageDescription") == "Photo de mariage"
        assert "Marie" in (tags.get("Keywords") or [])

    def test_gps_written(self, tmp_path):
        import json
        import subprocess

        photo = make_photo()
        photo.metadata.gps_lat = 48.8566
        photo.metadata.gps_lon = 2.3522
        path, warnings = export_photo(
            photo, tmp_path, ExportSettings(fmt=ExportFormat.JPEG), 0
        )
        assert warnings == []
        result = subprocess.run(
            ["exiftool", "-j", "-n", str(path)], capture_output=True, check=True
        )
        tags = json.loads(result.stdout)[0]
        assert tags.get("GPSLatitude") == pytest.approx(48.8566)
        assert tags.get("GPSLongitude") == pytest.approx(2.3522)

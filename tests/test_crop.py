"""Tests du recadrage manuel : conversion coordonnées écran → image, restauration."""
from __future__ import annotations

from PIL import Image

from photoscan.crop import is_usable_crop, map_display_rect_to_image
from photoscan.models import Photo, PhotoMetadata


class TestMapDisplayRect:
    def test_identity_when_same_size(self):
        assert map_display_rect_to_image((10, 20, 30, 40), (100, 200), (100, 200)) == (10, 20, 30, 40)

    def test_scales_up(self):
        rect = map_display_rect_to_image((5, 5, 10, 10), (100, 100), (400, 400))
        assert rect == (20, 20, 40, 40)

    def test_scales_down(self):
        rect = map_display_rect_to_image((100, 100, 50, 50), (400, 400), (200, 200))
        assert rect == (50, 50, 25, 25)

    def test_clamps_to_image_bounds(self):
        rect = map_display_rect_to_image((90, 90, 50, 50), (100, 100), (200, 200))
        x, y, w, h = rect
        assert x + w <= 200 and y + h <= 200

    def test_negative_origin_clamped(self):
        rect = map_display_rect_to_image((-10, -10, 30, 30), (100, 100), (100, 100))
        assert rect[0] >= 0 and rect[1] >= 0

    def test_zero_display_size(self):
        assert map_display_rect_to_image((1, 1, 5, 5), (0, 0), (100, 100)) == (0, 0, 0, 0)


class TestUsableCrop:
    def test_too_small(self):
        assert not is_usable_crop((0, 0, 10, 10))

    def test_ok(self):
        assert is_usable_crop((0, 0, 20, 20))


class TestPhotoResetCrop:
    def make_photo(self) -> Photo:
        return Photo(image=Image.new("RGB", (400, 300), (10, 20, 30)),
                     metadata=PhotoMetadata(title="X"))

    def test_crop_then_reset_restores_original(self):
        photo = self.make_photo()
        photo.source_image = photo.image
        photo.image = photo.image.crop((10, 10, 210, 160))
        assert photo.image.size == (200, 150)
        assert photo.reset_crop() is True
        assert photo.image.size == (400, 300)
        assert photo.source_image is None

    def test_reset_without_crop_is_noop(self):
        photo = self.make_photo()
        assert photo.reset_crop() is False
        assert photo.image.size == (400, 300)

    def test_second_manual_crop_keeps_oldest_source(self):
        photo = self.make_photo()
        original = photo.image
        photo.source_image = original
        photo.image = original.crop((0, 0, 200, 200))
        photo.image = photo.image.crop((0, 0, 100, 100))
        photo.reset_crop()
        assert photo.image is original

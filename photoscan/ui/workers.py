"""Threads de travail : scan et détection exécutés hors de l'interface."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal
from PIL import Image

from ..detector import detect_photos
from ..models import Photo
from ..scanner import ScannerDevice


class ScanWorker(QThread):
    success = Signal(Image.Image)
    failure = Signal(str)

    def __init__(self, device: ScannerDevice, dpi: int, mode: str, parent=None) -> None:
        super().__init__(parent)
        self.device = device
        self.dpi = dpi
        self.mode = mode

    def run(self) -> None:
        from ..scanner import ScanError, ScanimageBackend

        try:
            image = ScanimageBackend().scan(self.device.name, self.dpi, self.mode)
        except ScanError as exc:
            self.failure.emit(str(exc))
            return
        self.success.emit(image)


class DetectWorker(QThread):
    success = Signal(list)  # list[Photo]
    failure = Signal(str)

    def __init__(self, scan_image: Image.Image, parent=None) -> None:
        super().__init__(parent)
        self.scan_image = scan_image

    def run(self) -> None:
        try:
            detections = detect_photos(self.scan_image)
        except Exception as exc:  # pragma: no cover - sécurité d'exécution
            self.failure.emit(f"La détection a échoué : {exc}")
            return
        photos = [Photo(image=d.image, bbox=d.bbox) for d in detections]
        self.success.emit(photos)

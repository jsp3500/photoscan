"""Modèles de données : photo, session de scan, métadonnées."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime

import numpy as np
from PIL import Image


def sanitize_filename(name: str, max_len: int = 80) -> str:
    """Nettoie une chaîne pour servir de nom de fichier."""
    name = unicodedata.normalize("NFKD", name)
    name = name.encode("ascii", "ignore").decode("ascii")
    name = re.sub(r"[^\w\- ]+", "", name).replace("_", "-")
    name = re.sub(r"\s+", "-", name.strip()).strip("-")
    return name[:max_len]


@dataclass
class PhotoMetadata:
    """Métadonnées descriptives d'une photo numérisée."""

    title: str = ""
    description: str = ""
    date_taken: date | None = None
    place: str = ""
    city: str = ""
    country: str = ""
    gps_lat: float | None = None
    gps_lon: float | None = None
    people: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    def to_exiftool_args(self) -> list[str]:
        """Traduit les métadonnées en arguments exiftool (EXIF + IPTC + XMP)."""
        args: list[str] = []
        if self.title:
            args += ["-XMP-dc:Title=" + self.title, "-IPTC:ObjectName=" + self.title]
        if self.description:
            args += [
                "-EXIF:ImageDescription=" + self.description,
                "-XMP-dc:Description=" + self.description,
            ]
        if self.date_taken:
            args += ["-EXIF:DateTimeOriginal=" + self.date_taken.strftime("%Y:%m:%d 00:00:00")]
        if self.place:
            args += ["-XMP-iptcCore:Location=" + self.place, "-IPTC:Sub-location=" + self.place]
        if self.city:
            args += ["-IPTC:City=" + self.city, "-XMP-photoshop:City=" + self.city]
        if self.country:
            args += ["-IPTC:Country-PrimaryLocationName=" + self.country]
        if self.gps_lat is not None and self.gps_lon is not None:
            lat_ref = "N" if self.gps_lat >= 0 else "S"
            lon_ref = "E" if self.gps_lon >= 0 else "W"
            args += [
                f"-GPSLatitude#={abs(self.gps_lat)}",
                f"-GPSLatitudeRef={lat_ref}",
                f"-GPSLongitude#={abs(self.gps_lon)}",
                f"-GPSLongitudeRef={lon_ref}",
            ]
        keywords = [p for p in self.people if p] + [t for t in self.tags if t]
        if keywords:
            for kw in keywords:
                args += ["-IPTC:Keywords=" + kw, "-XMP-dc:Subject=" + kw]
        return args


@dataclass
class Photo:
    """Une photo individuelle extraite d'un scan."""

    image: Image.Image
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)
    rotation: int = 0
    metadata: PhotoMetadata = field(default_factory=PhotoMetadata)
    source_image: Image.Image | None = None

    @property
    def display_name(self) -> str:
        return self.metadata.title or "Photo sans titre"

    def rotated_image(self) -> Image.Image:
        if self.rotation % 360 == 0:
            return self.image
        return self.image.rotate(-self.rotation, expand=True)

    def reset_crop(self) -> bool:
        """Restaure le recadrage automatique d'origine. Retourne True si fait."""
        if self.source_image is None:
            return False
        self.image = self.source_image
        self.source_image = None
        return True

    def date_str(self) -> str:
        return self.metadata.date_taken.isoformat() if self.metadata.date_taken else ""

    def build_filename(self, pattern: str, index: int) -> str:
        """Construit un nom de fichier depuis un motif : {titre}, {date}, {n}."""
        meta = self.metadata
        title = sanitize_filename(meta.title) if meta.title else ""
        date_part = meta.date_taken.isoformat() if meta.date_taken else ""
        name = pattern.format(titre=title, date=date_part, n=f"{index + 1:03d}")
        name = sanitize_filename(name)
        if not name:
            name = f"photo-{index + 1:03d}"
        return name
@dataclass
class ScanSession:
    """Une session de numérisation : un scan du plateau et les photos détectées."""

    scan_image: Image.Image | None = None
    scanner_name: str = ""
    dpi: int = 600
    scanned_at: datetime = field(default_factory=datetime.now)
    photos: list[Photo] = field(default_factory=list)

    def to_array(self) -> np.ndarray | None:
        if self.scan_image is None:
            return None
        return np.array(self.scan_image.convert("RGB"))[:, :, ::-1].copy()

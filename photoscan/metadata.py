"""Export des photos et écriture des métadonnées (EXIF, IPTC, XMP) via exiftool."""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


from .models import Photo


class ExportFormat(Enum):
    TIFF = ("TIFF (archive, sans perte)", ".tif")
    PNG = ("PNG (sans perte)", ".png")
    JPEG = ("JPEG (compressé)", ".jpg")


class TiffCompression(Enum):
    NONE = ("Aucune (fichier volumineux)", "no")
    LZW = ("LZW (recommandé)", "tiff_lzw")
    ZIP = ("ZIP/Deflate", "tiff_deflate")


@dataclass
class ExportSettings:
    fmt: ExportFormat = ExportFormat.TIFF
    tiff_compression: TiffCompression = TiffCompression.LZW
    jpeg_quality: int = 95
    write_metadata: bool = True
    filename_pattern: str = "{date}_{titre}"
    overwrite: bool = False


def exiftool_available() -> bool:
    return shutil.which("exiftool") is not None


def _save_image(photo: Photo, path: Path, settings: ExportSettings) -> None:
    image = photo.rotated_image()
    if settings.fmt is ExportFormat.TIFF:
        kwargs: dict = {"compression": settings.tiff_compression.value[1]}
    elif settings.fmt is ExportFormat.JPEG:
        kwargs = {
            "quality": settings.jpeg_quality,
            "optimize": True,
            "subsampling": 0 if settings.jpeg_quality >= 90 else 2,
        }
    else:
        kwargs = {"optimize": True}
    image.save(path, **kwargs)


def _apply_metadata(path: Path, photo: Photo) -> list[str]:
    """Écrit les métadonnées dans le fichier avec exiftool. Retourne les avertissements."""
    args = photo.metadata.to_exiftool_args()
    if not args:
        return []
    cmd = ["exiftool", "-overwrite_original", "-charset", "filename=utf8", *args, str(path)]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=60, check=False)
    except FileNotFoundError:
        return [
            "exiftool n'est pas installé : les métadonnées n'ont pas été écrites. "
            "Installez-le avec : sudo apt install libimage-exiftool-perl"
        ]
    except subprocess.TimeoutExpired:
        return ["exiftool n'a pas répondu : métadonnées non écrites."]
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace").strip()
        return [f"exiftool a échoué sur {path.name} : {stderr}"]
    return []


def export_photo(photo: Photo, directory: Path, settings: ExportSettings, index: int) -> tuple[Path, list[str]]:
    """Exporte une photo vers directory et y écrit ses métadonnées.

    Retourne (chemin écrit, avertissements éventuels).
    """
    directory.mkdir(parents=True, exist_ok=True)
    stem = photo.build_filename(settings.filename_pattern, index)
    path = directory / f"{stem}{settings.fmt.value[1]}"
    if path.exists() and not settings.overwrite:
        counter = 1
        while True:
            candidate = directory / f"{stem}-{counter}{settings.fmt.value[1]}"
            if not candidate.exists():
                path = candidate
                break
            counter += 1
    _save_image(photo, path, settings)
    warnings: list[str] = []
    if settings.write_metadata:
        warnings = _apply_metadata(path, photo)
    return path, warnings

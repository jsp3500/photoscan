"""Accès au scanner via SANE (scanimage) et backends de substitution pour la démo."""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

SCANIMAGE_TIMEOUT = 120


class ScanError(RuntimeError):
    """Erreur de numérisation avec message orienté utilisateur."""


@dataclass
class ScannerDevice:
    name: str
    label: str


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            cmd, capture_output=True, timeout=timeout, check=False
        )
    except FileNotFoundError as exc:
        raise ScanError(
            f"Commande introuvable : {cmd[0]}. "
            f"Installez SANE (paquet sane-utils sous Debian/Ubuntu)."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise ScanError(f"Le scanner n'a pas répondu dans les {timeout} secondes.") from exc


def scanimage_available() -> bool:
    return shutil.which("scanimage") is not None


def list_scanners() -> list[ScannerDevice]:
    """Liste les scanners détectés par SANE (`scanimage -L`)."""
    result = _run(["scanimage", "-L"], timeout=30)
    output = result.stdout.decode("utf-8", "replace") + result.stderr.decode("utf-8", "replace")
    devices: list[ScannerDevice] = []
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("device `") and "` is a " in line:
            name = line.split("`")[1]
            label = line.split("` is a ", 1)[1].rstrip()
            devices.append(ScannerDevice(name=name, label=label))
    if not devices and result.returncode != 0:
        raise ScanError(_explain_scan_failure(output))
    return devices


def _explain_scan_failure(output: str) -> str:
    if "No scanners were identified" in output:
        return (
            "Aucun scanner détecté par SANE.\n"
            "Vérifiez que le scanner est branché et allumé, que son pilote SANE est "
            "installé, et que votre utilisateur a accès au périphérique "
            "(groupe « scanner » ou règle udev)."
        )
    detail = output.strip().splitlines()
    return "SANE n'a pas pu lister les scanners :\n" + (detail[0] if detail else output)


class ScanimageBackend:
    """Backend réel : appelle scanimage pour numériser le plateau complet."""

    def scan(self, device_name: str, dpi: int, mode: str = "Color") -> Image.Image:
        cmd = [
            "scanimage",
            "-d", device_name,
            "--resolution", str(dpi),
            "--mode", mode,
            "--format=png",
        ]
        result = _run(cmd, timeout=SCANIMAGE_TIMEOUT)
        if result.returncode != 0 or not result.stdout:
            stderr = result.stderr.decode("utf-8", "replace").strip()
            raise ScanError(f"Le scan a échoué : {stderr or 'sortie vide du scanner'}")
        try:
            from io import BytesIO

            return Image.open(BytesIO(result.stdout)).convert("RGB")
        except Exception as exc:
            raise ScanError(f"Sortie du scanner illisible : {exc}") from exc


class FileBackend:
    """Backend de démonstration : charge une image depuis le disque."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def scan(self, device_name: str = "", dpi: int = 0, mode: str = "Color") -> Image.Image:
        if not self.path.exists():
            raise ScanError(f"Image introuvable : {self.path}")
        return Image.open(self.path).convert("RGB")

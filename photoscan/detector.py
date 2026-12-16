"""Détection et séparation automatique des photos posées sur le plateau.

Principe : les photos se détachent du fond du plateau (blanc si le couvercle
est ouvert, noir s'il est fermé). On binarise (Otsu, polarité détectée sur les
bords), on nettoie à la morphologie, puis on extrait chaque blob rectangulaire
avec redressement de perspective.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

MAX_WORK_WIDTH = 3000


@dataclass
class Detection:
    """Une photo détectée sur le scan."""

    image: Image.Image
    bbox: tuple[int, int, int, int]  # x, y, w, h sur le scan d'origine


def detect_photos(
    scan: Image.Image,
    min_area_frac: float = 0.004,
    max_area_frac: float = 0.92,
    min_aspect: float = 0.22,
    max_aspect: float = 4.5,
) -> list[Detection]:
    """Détecte les photos posées sur le plateau et les sépare.

    Args:
        scan: image du plateau complet (RGB).
        min_area_frac: aire minimale d'une photo, fraction de l'image.
        max_area_frac: aire maximale (exclut le fond entier détecté comme blob).
        min_aspect / max_aspect: bornes du ratio largeur/hauteur.

    Returns:
        Liste de Detection, triées en ordre de lecture (rangées de haut en bas).
    """
    rgb = np.array(scan.convert("RGB"))
    scale = 1.0
    work = rgb
    if rgb.shape[1] > MAX_WORK_WIDTH:
        scale = MAX_WORK_WIDTH / rgb.shape[1]
        work = cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    mask = _photos_mask(work)
    contours = _photo_contours(mask, min_area_frac, max_area_frac, min_aspect, max_aspect)
    detections: list[Detection] = []
    for contour in contours:
        crop = _extract(work, contour)
        if crop is None:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        inv = 1.0 / scale
        bbox = (
            int(x * inv), int(y * inv),
            int(w * inv), int(h * inv),
        )
        detections.append(Detection(image=crop, bbox=bbox))
    return _sort_reading_order(detections)


def _photos_mask(work: np.ndarray) -> np.ndarray:
    """Masque binaire où les photos sont blanches, le fond noir."""
    gray = cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)
    gray = cv2.medianBlur(gray, 5)
    border = _border_pixels(gray)
    background_bright = float(np.median(border)) > 127
    flag = cv2.THRESH_BINARY_INV if background_bright else cv2.THRESH_BINARY
    _, mask = cv2.threshold(gray, 0, 255, flag + cv2.THRESH_OTSU)
    return mask


def _border_pixels(gray: np.ndarray) -> np.ndarray:
    h, w = gray.shape
    band = max(2, min(h, w) // 50)
    return np.concatenate(
        [
            gray[:band, :].ravel(),
            gray[-band:, :].ravel(),
            gray[:, :band].ravel(),
            gray[:, -band:].ravel(),
        ]
    )


def _photo_contours(
    mask: np.ndarray,
    min_area_frac: float,
    max_area_frac: float,
    min_aspect: float,
    max_aspect: float,
) -> list[np.ndarray]:
    total = float(mask.shape[0] * mask.shape[1])
    k = max(3, int(min(mask.shape) * 0.006) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    opened = cv2.morphologyEx(closed, cv2.MORPH_OPEN, kernel)

    contours, _ = cv2.findContours(opened, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    kept: list[np.ndarray] = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < min_area_frac * total or area > max_area_frac * total:
            continue
        (_cx, _cy), (rw, rh), _angle = cv2.minAreaRect(contour)
        if rw == 0 or rh == 0:
            continue
        aspect = max(rw, rh) / min(rw, rh)
        if aspect < 1 / max_aspect or aspect > max_aspect:
            continue
        rect_area = rw * rh
        if rect_area > 0 and area / rect_area < 0.55:
            continue
        kept.append(contour)
    return kept


def _extract(work: np.ndarray, contour: np.ndarray) -> Image.Image | None:
    """Recadre une photo détectée en la redressant (perspective si quadrilatère)."""
    hull = cv2.convexHull(contour)
    peri = cv2.arcLength(hull, True)
    approx = cv2.approxPolyDP(hull, 0.02 * peri, True)
    contour_area = cv2.contourArea(contour)
    if len(approx) == 4 and cv2.isContourConvex(approx) and cv2.contourArea(approx) >= 0.85 * contour_area:
        return _perspective_crop(work, approx.reshape(4, 2).astype(np.float32))
    return _rect_crop(work, contour)


def _order_corners(pts: np.ndarray) -> np.ndarray:
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    return np.array(
        [
            pts[np.argmin(s)],   # haut-gauche
            pts[np.argmin(d)],   # haut-droit
            pts[np.argmax(s)],   # bas-droit
            pts[np.argmax(d)],   # bas-gauche
        ],
        dtype=np.float32,
    )


def _perspective_crop(work: np.ndarray, quad: np.ndarray) -> Image.Image | None:
    corners = _order_corners(quad)
    widths = [
        np.linalg.norm(corners[1] - corners[0]),
        np.linalg.norm(corners[2] - corners[3]),
    ]
    heights = [
        np.linalg.norm(corners[3] - corners[0]),
        np.linalg.norm(corners[2] - corners[1]),
    ]
    w = int(round(max(widths)))
    h = int(round(max(heights)))
    if w < 16 or h < 16:
        return None
    dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float32)
    matrix = cv2.getPerspectiveTransform(corners, dst)
    warped = cv2.warpPerspective(
        work, matrix, (w, h), flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return Image.fromarray(warped)


def _rect_crop(work: np.ndarray, contour: np.ndarray) -> Image.Image | None:
    (_cx, _cy), (rw, rh), angle = cv2.minAreaRect(contour)
    if rw < 16 or rh < 16:
        return None
    box = cv2.boxPoints(((_cx, _cy), (rw, rh), angle))
    return _perspective_crop(work, box)


def _sort_reading_order(detections: list[Detection]) -> list[Detection]:
    """Trie en ordre de lecture : rangées de haut en bas, gauche à droite."""
    if not detections:
        return []
    heights = [d.bbox[3] for d in detections]
    median_h = sorted(heights)[len(heights) // 2]
    tolerance = median_h * 0.6
    keyed = sorted(detections, key=lambda d: (d.bbox[1], d.bbox[0]))
    rows: list[list[Detection]] = []
    for det in keyed:
        if rows and abs(det.bbox[1] - rows[-1][0].bbox[1]) <= tolerance:
            rows[-1].append(det)
        else:
            rows.append([det])
    result: list[Detection] = []
    for row in rows:
        result.extend(sorted(row, key=lambda d: d.bbox[0]))
    return result

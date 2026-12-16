"""Utilitaires de recadrage manuel : conversion des coordonnées écran → image."""
from __future__ import annotations


def map_display_rect_to_image(
    rect: tuple[int, int, int, int],
    display_size: tuple[int, int],
    image_size: tuple[int, int],
) -> tuple[int, int, int, int]:
    """Convertit un rectangle sélectionné à l'écran en coordonnées image.

    Args:
        rect: (x, y, w, h) dans l'image affichée (mise à l'échelle).
        display_size: (largeur, hauteur) de l'image affichée.
        image_size: (largeur, hauteur) de l'image d'origine.

    Returns:
        (x, y, w, h) en pixels d'image, borné aux dimensions de l'image.
    """
    if display_size[0] <= 0 or display_size[1] <= 0:
        return (0, 0, 0, 0)
    sx = image_size[0] / display_size[0]
    sy = image_size[1] / display_size[1]
    x, y, w, h = rect
    ix = max(0, int(round(x * sx)))
    iy = max(0, int(round(y * sy)))
    iw = max(0, min(image_size[0] - ix, int(round(w * sx))))
    ih = max(0, min(image_size[1] - iy, int(round(h * sy))))
    return (ix, iy, iw, ih)


def is_usable_crop(rect: tuple[int, int, int, int], min_size: int = 16) -> bool:
    """Un recadrage doit avoir une taille minimale pour être appliqué."""
    _x, _y, w, h = rect
    return w >= min_size and h >= min_size

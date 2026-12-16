"""Point d'entrée de PhotoScan.

    photoscan                # interface normale (scanner SANE)
    photoscan --demo         # charge une image de plateau simulée
    photoscan --image FICHIER  # charge un scan existant depuis le disque
"""
from __future__ import annotations

import argparse
import sys


def main() -> int:
    parser = argparse.ArgumentParser(prog="photoscan", description=__doc__)
    parser.add_argument("--demo", action="store_true", help="charger le scan de démonstration")
    parser.add_argument("--image", help="charger un fichier de scan existant")
    args = parser.parse_args()

    from PySide6.QtWidgets import QApplication

    from .ui.main_window import MainWindow

    app = QApplication(sys.argv)
    window = MainWindow(demo=args.demo, image_path=args.image)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

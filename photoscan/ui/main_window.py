"""Fenêtre principale : scan, galerie, fiche photo, export."""
from __future__ import annotations

from datetime import date

from PIL import Image
from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QAction, QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRubberBand,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..crop import is_usable_crop, map_display_rect_to_image
from ..metadata import export_photo, exiftool_available
from ..models import Photo, ScanSession
from ..scanner import ScannerDevice, ScanError, list_scanners, scanimage_available
from . import workers
from .export_dialog import ExportDialog

THUMB_SIZE = 140


def pil_to_pixmap(image: Image.Image) -> QPixmap:
    image = image.convert("RGBA")
    data = image.tobytes("raw", "RGBA")
    qimage = QImage(data, image.width, image.height, image.width * 4, QImage.Format_RGBA8888)
    return QPixmap.fromImage(qimage.copy())


class ScanPage(QWidget):
    """Choix du scanner, réglages et lancement du scan."""

    def __init__(self, session: ScanSession, parent=None) -> None:
        super().__init__(parent)
        self.session = session
        self.scanners: list[ScannerDevice] = []

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        form = QFormLayout()
        layout.addLayout(form)

        scanner_row = QHBoxLayout()
        self.scanner_combo = QComboBox()
        refresh_btn = QPushButton("Rafraîchir")
        refresh_btn.clicked.connect(self.refresh_scanners)
        scanner_row.addWidget(self.scanner_combo, stretch=1)
        scanner_row.addWidget(refresh_btn)
        form.addRow("Scanner :", scanner_row)

        self.dpi_spin = QSpinBox()
        self.dpi_spin.setRange(150, 2400)
        self.dpi_spin.setValue(600)
        self.dpi_spin.setSuffix(" dpi")
        self.dpi_spin.setToolTip("600 dpi conseillé pour des tirages jusqu'à 13×18 cm.")
        form.addRow("Résolution :", self.dpi_spin)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Color", "Gray"])
        form.addRow("Mode :", self.mode_combo)

        self.scan_button = QPushButton("Scanner le plateau")
        self.scan_button.setFixedHeight(40)
        layout.addWidget(self.scan_button)

        if not scanimage_available():
            hint = QLabel(
                "scanimage (SANE) est introuvable : installez le paquet « sane-utils »\n"
                "ou utilisez « Ouvrir un scan… » / le mode démo pour tester l'application."
            )
            hint.setWordWrap(True)
            layout.addWidget(hint)

        self.preview = QLabel("Aucun scan pour l'instant.\n"
                              "Posez plusieurs photos sur le plateau puis lancez le scan.")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFrameShape(QFrame.StyledPanel)
        self.preview.setMinimumHeight(280)
        self.preview.setScaledContents(False)
        layout.addWidget(self.preview, stretch=1)

        self.status_label = QLabel("")
        layout.addWidget(self.status_label)
        self.refresh_scanners()

    def refresh_scanners(self) -> None:
        self.scanner_combo.clear()
        try:
            self.scanners = list_scanners()
        except ScanError as exc:
            self.status_label.setText(str(exc))
            return
        for device in self.scanners:
            self.scanner_combo.addItem(device.label, device.name)
        if not self.scanners:
            self.status_label.setText(
                "Aucun scanner détecté par SANE. Vérifiez le branchement et les permissions."
            )

    def current_device(self) -> ScannerDevice | None:
        index = self.scanner_combo.currentIndex()
        if 0 <= index < len(self.scanners):
            return self.scanners[index]
        return None

    def set_preview(self, image: Image.Image) -> None:
        pixmap = pil_to_pixmap(image)
        scaled = pixmap.scaled(
            self.preview.width(), self.preview.height(),
            Qt.KeepAspectRatio, Qt.SmoothTransformation,
        )
        self.preview.setPixmap(scaled)


class CropCanvas(QLabel):
    """Affiche une photo et permet de tracer le rectangle à conserver."""

    selection_changed = Signal(bool)
    MIN_SELECTION = 6

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumSize(420, 420)
        self.setCursor(Qt.CrossCursor)
        self._rubber = QRubberBand(QRubberBand.Rectangle, self)
        self._origin = QPoint()
        self._selection: QRect | None = None

    def set_image(self, image: Image.Image) -> None:
        self._full_pixmap = pil_to_pixmap(image)
        self._refresh_pixmap()

    def clear_selection(self) -> None:
        self._rubber.hide()
        if self._selection is not None:
            self._selection = None
            self.selection_changed.emit(False)

    def get_selection(self) -> QRect | None:
        return self._selection

    def _refresh_pixmap(self) -> None:
        full = getattr(self, "_full_pixmap", None)
        if full is None:
            self.clear()
            return
        scaled = full.scaled(
            self.width(), self.height(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.setPixmap(scaled)

    def _offset(self) -> QPoint:
        pixmap = self.pixmap()
        if pixmap is None:
            return QPoint(0, 0)
        return QPoint(
            (self.width() - pixmap.width()) // 2, (self.height() - pixmap.height()) // 2
        )

    def _pixmap_rect(self) -> QRect:
        pixmap = self.pixmap()
        if pixmap is None:
            return QRect()
        return QRect(QPoint(0, 0), pixmap.size()).translated(self._offset())

    def resizeEvent(self, event) -> None:  # noqa: N802 (API Qt)
        super().resizeEvent(event)
        self._refresh_pixmap()

    def mousePressEvent(self, event) -> None:  # noqa: N802 (API Qt)
        if (
            event.button() == Qt.LeftButton
            and self._pixmap_rect().contains(event.position().toPoint())
        ):
            self._origin = event.position().toPoint()
            self._rubber.setGeometry(QRect(self._origin, QSize()))
            self._rubber.show()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (API Qt)
        if self._rubber.isVisible():
            self._rubber.setGeometry(
                QRect(self._origin, event.position().toPoint()).normalized()
            )
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (API Qt)
        if self._rubber.isVisible() and event.button() == Qt.LeftButton:
            rect = self._rubber.geometry().intersected(self._pixmap_rect())
            self._rubber.hide()
            selection = rect.translated(-self._offset())
            if (
                selection.width() >= self.MIN_SELECTION
                and selection.height() >= self.MIN_SELECTION
            ):
                self._selection = selection
                self.selection_changed.emit(True)
            else:
                self._selection = None
                self.selection_changed.emit(False)
        super().mouseReleaseEvent(event)


class PhotoPage(QWidget):
    """Visualisation d'une photo et saisie de ses métadonnées."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.photo: Photo | None = None
        self.on_photo_changed = lambda: None

        layout = QHBoxLayout(self)
        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        self.view_stack = QStackedWidget()

        normal_page = QWidget()
        normal_layout = QVBoxLayout(normal_page)
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setFrameShape(QFrame.StyledPanel)
        self.image_label.setMinimumSize(420, 420)
        normal_layout.addWidget(self.image_label, stretch=1)

        nav_row = QHBoxLayout()
        rotate_left = QPushButton("⟲ Pivoter à gauche")
        rotate_right = QPushButton("⟳ Pivoter à droite")
        rotate_left.clicked.connect(lambda: self.rotate(-90))
        rotate_right.clicked.connect(lambda: self.rotate(90))
        self.reset_crop_btn = QPushButton("Restaurer le recadrage auto")
        self.reset_crop_btn.setToolTip(
            "Annule le recadrage manuel et retrouve le découpage automatique d'origine."
        )
        self.reset_crop_btn.setEnabled(False)
        self.reset_crop_btn.clicked.connect(self._reset_crop)
        crop_btn = QPushButton("✂ Recadrer…")
        crop_btn.setToolTip("Tracer vous-même la zone à conserver.")
        crop_btn.clicked.connect(self._enter_crop_mode)
        export_btn = QPushButton("Exporter cette photo…")
        export_btn.clicked.connect(self._export_single)
        nav_row.addWidget(rotate_left)
        nav_row.addWidget(rotate_right)
        nav_row.addWidget(self.reset_crop_btn)
        nav_row.addWidget(crop_btn)
        nav_row.addStretch(1)
        nav_row.addWidget(export_btn)
        normal_layout.addLayout(nav_row)
        self.view_stack.addWidget(normal_page)

        crop_page = QWidget()
        crop_layout = QVBoxLayout(crop_page)
        self.crop_canvas = CropCanvas()
        crop_layout.addWidget(self.crop_canvas, stretch=1)
        crop_row = QHBoxLayout()
        self.crop_apply_btn = QPushButton("Appliquer le recadrage")
        self.crop_apply_btn.setEnabled(False)
        self.crop_apply_btn.clicked.connect(self._apply_crop)
        self.crop_canvas.selection_changed.connect(self.crop_apply_btn.setEnabled)
        crop_cancel_btn = QPushButton("Annuler")
        crop_cancel_btn.clicked.connect(self._exit_crop_mode)
        crop_hint = QLabel("Tracez avec la souris le rectangle à conserver.")
        crop_row.addWidget(self.crop_apply_btn)
        crop_row.addWidget(crop_cancel_btn)
        crop_row.addStretch(1)
        crop_row.addWidget(crop_hint)
        crop_layout.addLayout(crop_row)
        self.view_stack.addWidget(crop_page)

        left_layout.addWidget(self.view_stack)
        splitter.addWidget(left)

        right = QWidget()
        form = QFormLayout(right)
        form.setLabelAlignment(Qt.AlignRight)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Ex. : Vacances Été 1968")
        form.addRow("Titre :", self.title_edit)

        date_row = QHBoxLayout()
        self.date_known_check = QCheckBox("Date connue")
        self.date_known_check.setToolTip(
            "Cochez pour saisir la date de prise de vue ; décochez pour une date inconnue."
        )
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd/MM/yyyy")
        self.date_edit.setMinimumDate(date(1000, 1, 1))
        self.date_edit.setEnabled(False)
        self.date_known_check.toggled.connect(self.date_edit.setEnabled)
        date_row.addWidget(self.date_known_check)
        date_row.addWidget(self.date_edit)
        form.addRow("Date :", date_row)

        self.place_edit = QLineEdit()
        self.place_edit.setPlaceholderText("Lieu, adresse, monument…")
        form.addRow("Lieu :", self.place_edit)

        self.city_edit = QLineEdit()
        form.addRow("Ville :", self.city_edit)

        self.country_edit = QLineEdit()
        form.addRow("Pays :", self.country_edit)

        self.lat_edit = QLineEdit()
        self.lon_edit = QLineEdit()
        self.lat_edit.setPlaceholderText("48.8566")
        self.lon_edit.setPlaceholderText("2.3522")
        gps_row = QHBoxLayout()
        gps_row.addWidget(self.lat_edit)
        gps_row.addWidget(self.lon_edit)
        form.addRow("GPS (lat, lon) :", gps_row)

        self.people_edit = QPlainTextEdit()
        self.people_edit.setPlaceholderText("Une personne par ligne")
        self.people_edit.setFixedHeight(72)
        form.addRow("Personnes :", self.people_edit)

        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("Séparées par des virgules")
        form.addRow("Tags :", self.tags_edit)

        self.description_edit = QPlainTextEdit()
        self.description_edit.setPlaceholderText("Notes, contexte, anecdotes…")
        form.addRow("Description :", self.description_edit)

        self.info_label = QLabel("")
        self.info_label.setWordWrap(True)
        form.addRow(self.info_label)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

    def set_photo(self, photo: Photo | None) -> None:
        self.save_to_photo()
        self._exit_crop_mode()
        self.photo = photo
        self._update_crop_reset_state()
        if photo is None:
            self.image_label.clear()
            self.info_label.clear()
            return
        self._load_form()
        self._update_image()

    def _load_form(self) -> None:
        photo = self.photo
        assert photo is not None
        meta = photo.metadata
        self.title_edit.setText(meta.title)
        if meta.date_taken:
            self.date_known_check.setChecked(True)
            self.date_edit.setDate(meta.date_taken)
        else:
            self.date_known_check.setChecked(False)
        self.place_edit.setText(meta.place)
        self.city_edit.setText(meta.city)
        self.country_edit.setText(meta.country)
        self.lat_edit.setText("" if meta.gps_lat is None else str(meta.gps_lat))
        self.lon_edit.setText("" if meta.gps_lon is None else str(meta.gps_lon))
        self.people_edit.setPlainText("\n".join(meta.people))
        self.tags_edit.setText(", ".join(meta.tags))
        self.description_edit.setPlainText(meta.description)
        x, y, w, h = photo.bbox
        self.info_label.setText(f"Extraite du scan à la position ({x}, {y}), taille {w}×{h} px.")

    def save_to_photo(self) -> None:
        """Recopie le formulaire dans la photo affichée (appelé aux changements)."""
        photo = self.photo
        if photo is None:
            return
        meta = photo.metadata
        meta.title = self.title_edit.text().strip()
        meta.date_taken = self.date_edit.date().toPython() if self.date_known_check.isChecked() else None
        meta.place = self.place_edit.text().strip()
        meta.city = self.city_edit.text().strip()
        meta.country = self.country_edit.text().strip()
        meta.gps_lat = self._parse_float(self.lat_edit.text())
        meta.gps_lon = self._parse_float(self.lon_edit.text())
        meta.people = [line.strip() for line in self.people_edit.toPlainText().splitlines() if line.strip()]
        meta.tags = [t.strip() for t in self.tags_edit.text().split(",") if t.strip()]
        meta.description = self.description_edit.toPlainText().strip()
        self.on_photo_changed()

    @staticmethod
    def _parse_float(text: str) -> float | None:
        text = text.strip().replace(",", ".")
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None

    def _update_image(self) -> None:
        photo = self.photo
        if photo is None:
            return
        pixmap = pil_to_pixmap(photo.rotated_image())
        scaled = pixmap.scaled(
            self.image_label.width(), self.image_label.height(),
            Qt.KeepAspectRatio, Qt.SmoothTransformation,
        )
        self.image_label.setPixmap(scaled)

    def rotate(self, degrees: int) -> None:
        if self.photo is None:
            return
        self.photo.rotation = (self.photo.rotation + degrees) % 360
        self._update_image()

    def _enter_crop_mode(self) -> None:
        if self.photo is None:
            return
        self.crop_canvas.set_image(self.photo.rotated_image())
        self.view_stack.setCurrentWidget(self.crop_page)

    def _exit_crop_mode(self) -> None:
        if not hasattr(self, "crop_canvas"):
            return
        self.crop_canvas.clear_selection()
        self.view_stack.setCurrentIndex(0)

    def _apply_crop(self) -> None:
        photo = self.photo
        selection = self.crop_canvas.get_selection()
        if photo is None or selection is None:
            return
        pixmap = self.crop_canvas.pixmap()
        if pixmap is None:
            return
        rect = map_display_rect_to_image(
            (selection.x(), selection.y(), selection.width(), selection.height()),
            (pixmap.width(), pixmap.height()),
            photo.rotated_image().size,
        )
        if not is_usable_crop(rect):
            return
        rotated = photo.rotated_image()
        if photo.source_image is None:
            photo.source_image = photo.image
        photo.image = rotated.crop(rect)
        photo.rotation = 0
        self._exit_crop_mode()
        self._update_crop_reset_state()
        self._update_image()
        self.on_photo_changed()

    def _reset_crop(self) -> None:
        if self.photo is not None and self.photo.reset_crop():
            self._update_crop_reset_state()
            self._update_image()
            self.on_photo_changed()

    def _update_crop_reset_state(self) -> None:
        self.reset_crop_btn.setEnabled(
            self.photo is not None and self.photo.source_image is not None
        )

    def resizeEvent(self, event) -> None:  # noqa: N802 (API Qt)
        super().resizeEvent(event)
        self._update_image()

    def _export_single(self) -> None:
        if self.photo is None:
            return
        window = self.window()
        if hasattr(window, "export_photos"):
            window.export_photos([self.photo])


class MainWindow(QMainWindow):
    """Fenêtre principale de PhotoScan."""

    def __init__(self, demo: bool = False, image_path: str | None = None) -> None:
        super().__init__()
        self.setWindowTitle("PhotoScan — Numérisation et archivage de photos")
        self.resize(1280, 820)
        self.session = ScanSession()
        self.current_photo: Photo | None = None

        self._build_menu()
        self._build_ui()

        if image_path:
            self.load_scan_file(image_path)
        elif demo:
            self.load_demo()

    def _build_menu(self) -> None:
        menu = self.menuBar().addMenu("&Fichier")

        open_action = QAction("Ouvrir un &scan…", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._open_scan_file)
        menu.addAction(open_action)

        demo_action = QAction("Charger le scan de &démo", self)
        demo_action.setShortcut("Ctrl+D")
        demo_action.triggered.connect(self.load_demo)
        menu.addAction(demo_action)

        self.detect_action = QAction("&Détecter les photos", self)
        self.detect_action.setShortcut("Ctrl+R")
        self.detect_action.setEnabled(False)
        self.detect_action.triggered.connect(self.detect_photos)
        menu.addAction(self.detect_action)

        self.export_all_action = QAction("&Exporter tout…", self)
        self.export_all_action.setShortcut("Ctrl+E")
        self.export_all_action.setEnabled(False)
        self.export_all_action.triggered.connect(lambda: self.export_photos(self.session.photos))
        menu.addAction(self.export_all_action)

        menu.addSeparator()
        quit_action = QAction("&Quitter", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        menu.addAction(quit_action)

    def _build_ui(self) -> None:
        splitter = QSplitter(Qt.Horizontal)
        self.setCentralWidget(splitter)

        self.photo_list = QListWidget()
        self.photo_list.setIconSize(QSize(THUMB_SIZE, THUMB_SIZE))
        self.photo_list.setMaximumWidth(240)
        self.photo_list.currentRowChanged.connect(self._on_photo_selected)
        splitter.addWidget(self.photo_list)

        self.stack = QStackedWidget()
        self.scan_page = ScanPage(self.session)
        self.scan_page.scan_button.clicked.connect(self.start_scan)
        self.photo_page = PhotoPage()
        self.photo_page.on_photo_changed = self._refresh_current_item
        self.stack.addWidget(self.scan_page)
        self.stack.addWidget(self.photo_page)
        splitter.addWidget(self.stack)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        self.statusBar().showMessage("Prêt.")

    # ----- acquisition -------------------------------------------------

    def start_scan(self) -> None:
        device = self.scan_page.current_device()
        if device is None:
            QMessageBox.warning(
                self, "PhotoScan", "Aucun scanner sélectionné. Cliquez sur « Rafraîchir »."
            )
            return
        self.scan_button_set_enabled(False)
        self.statusBar().showMessage("Numérisation en cours, ne déplacez pas le plateau…")
        self.worker = workers.ScanWorker(device, self.scan_page.dpi_spin.value(),
                                         self.scan_page.mode_combo.currentText())
        self.worker.success.connect(self._scan_done)
        self.worker.failure.connect(self._scan_failed)
        self.worker.start()

    def scan_button_set_enabled(self, enabled: bool) -> None:
        self.scan_page.scan_button.setEnabled(enabled)

    def _scan_done(self, image: Image.Image) -> None:
        self.scan_button_set_enabled(True)
        self.session.scan_image = image
        self.scan_page.set_preview(image)
        self.detect_action.setEnabled(True)
        self.statusBar().showMessage("Scan terminé. Détection des photos…")
        self.detect_photos()

    def _scan_failed(self, message: str) -> None:
        self.scan_button_set_enabled(True)
        self.statusBar().showMessage("Échec du scan.")
        QMessageBox.critical(self, "Échec du scan", message)

    def _open_scan_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Ouvrir un scan", "", "Images (*.png *.jpg *.jpeg *.tif *.tiff)"
        )
        if path:
            self.load_scan_file(path)

    def load_scan_file(self, path: str) -> None:
        try:
            image = Image.open(path).convert("RGB")
        except Exception as exc:
            QMessageBox.critical(self, "PhotoScan", f"Image illisible : {exc}")
            return
        self.session.scan_image = image
        self.session.scanner_name = path
        self.scan_page.set_preview(image)
        self.detect_action.setEnabled(True)
        self.detect_photos()

    def load_demo(self) -> None:
        from ..demo import default_demo_path

        self.load_scan_file(str(default_demo_path()))

    # ----- détection ---------------------------------------------------

    def detect_photos(self) -> None:
        if self.session.scan_image is None:
            return
        self.detect_action.setEnabled(False)
        self.statusBar().showMessage("Détection des photos sur le plateau…")
        self.detect_worker = workers.DetectWorker(self.session.scan_image)
        self.detect_worker.success.connect(self._detection_done)
        self.detect_worker.failure.connect(self._detection_failed)
        self.detect_worker.start()

    def _detection_done(self, photos: list[Photo]) -> None:
        self.detect_action.setEnabled(True)
        self.session.photos = photos
        self.photo_page.set_photo(None)
        self.current_photo = None
        self.photo_list.clear()
        for photo in photos:
            pixmap = pil_to_pixmap(photo.image).scaled(
                THUMB_SIZE, THUMB_SIZE, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            item = QListWidgetItem(photo.display_name)
            from PySide6.QtGui import QIcon

            item.setIcon(QIcon(pixmap))
            self.photo_list.addItem(item)
        self.export_all_action.setEnabled(bool(photos))
        if photos:
            self.stack.setCurrentWidget(self.photo_page)
            self.photo_list.setCurrentRow(0)
            self.statusBar().showMessage(f"{len(photos)} photo(s) détectée(s).")
        else:
            self.statusBar().showMessage(
                "Aucune photo détectée : vérifiez le contraste entre les photos et le fond du plateau."
            )

    def _detection_failed(self, message: str) -> None:
        self.detect_action.setEnabled(True)
        QMessageBox.critical(self, "PhotoScan", message)

    # ----- galerie / fiche ---------------------------------------------

    def _on_photo_selected(self, row: int) -> None:
        if 0 <= row < len(self.session.photos):
            self.current_photo = self.session.photos[row]
            self.photo_page.set_photo(self.current_photo)
        else:
            self.current_photo = None

    def _refresh_current_item(self) -> None:
        row = self.photo_list.currentRow()
        if self.current_photo is not None and 0 <= row < len(self.session.photos):
            self.photo_list.item(row).setText(self.current_photo.display_name)

    # ----- export ------------------------------------------------------

    def export_photos(self, photos: list[Photo]) -> None:
        if not photos:
            return
        self.photo_page.save_to_photo()
        dialog = ExportDialog(self)
        if dialog.exec() != ExportDialog.Accepted:
            return
        settings = dialog.settings()
        if not exiftool_available() and settings.write_metadata:
            answer = QMessageBox.question(
                self, "exiftool absent",
                "exiftool n'est pas installé : les photos seront exportées sans "
                "métadonnées.\nContinuer quand même ?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        directory = dialog.target_directory()
        warnings: list[str] = []
        written: list[str] = []
        try:
            for index, photo in enumerate(photos):
                path, photo_warnings = export_photo(photo, directory, settings, index)
                written.append(path.name)
                warnings.extend(photo_warnings)
        except Exception as exc:
            QMessageBox.critical(self, "Échec de l'export", str(exc))
            return
        message = f"{len(written)} fichier(s) exporté(s) dans {directory}.\n" + "\n".join(written[:10])
        if len(written) > 10:
            message += f"\n… et {len(written) - 10} autre(s)"
        if warnings:
            QMessageBox.warning(self, "Export terminé avec avertissements", message + "\n\n" + "\n".join(warnings))
        else:
            QMessageBox.information(self, "Export terminé", message)
        self.statusBar().showMessage(f"Export : {len(written)} fichier(s) dans {directory}")

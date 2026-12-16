"""Boîte de dialogue d'export : format, qualité, nommage, destination."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from ..metadata import ExportFormat, ExportSettings, TiffCompression

_FORMAT_TOOLTIPS = {
    ExportFormat.TIFF: "Recommandé pour l'archivage : aucune perte, métadonnées complètes.",
    ExportFormat.PNG: "Sans perte, plus léger que TIFF, idéal partage/web.",
    ExportFormat.JPEG: "Compressé avec pertes. Qualité 95+ quasi invisible à l'œil.",
}


class ExportDialog(QDialog):
    """Configure un export (une photo ou toute la session)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Exporter les photos")
        self.setMinimumWidth(480)
        self.directory = str(Path.home() / "Photos" / "Numerisation")

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        layout.addLayout(form)

        self.format_combo = QComboBox()
        for fmt in ExportFormat:
            self.format_combo.addItem(fmt.value[0], fmt)
        self.format_combo.setCurrentIndex(0)
        self.format_combo.setToolTip("Format d'archivage conseillé : TIFF sans perte.")
        form.addRow("Format :", self.format_combo)

        self.compression_combo = QComboBox()
        for comp in TiffCompression:
            self.compression_combo.addItem(comp.value[0], comp)
        self.compression_combo.setCurrentIndex(1)
        form.addRow("Compression TIFF :", self.compression_combo)

        quality_row = QHBoxLayout()
        self.quality_slider = QSlider(Qt.Horizontal)
        self.quality_slider.setRange(60, 100)
        self.quality_slider.setValue(95)
        self.quality_label = QLabel("95")
        quality_row.addWidget(self.quality_slider)
        quality_row.addWidget(self.quality_label)
        form.addRow("Qualité JPEG :", quality_row)

        self.pattern_edit = QLineEdit("{date}_{titre}")
        self.pattern_edit.setToolTip(
            "Motifs disponibles : {titre}, {date}, {n} (numéro d'ordre)."
        )
        form.addRow("Nommage :", self.pattern_edit)

        dir_row = QHBoxLayout()
        self.dir_edit = QLineEdit(self.directory)
        browse = QPushButton("Parcourir…")
        browse.clicked.connect(self._browse)
        dir_row.addWidget(self.dir_edit)
        dir_row.addWidget(browse)
        form.addRow("Dossier :", dir_row)

        self.metadata_check = QCheckBox("Écrire les métadonnées (EXIF + IPTC) dans les fichiers")
        self.metadata_check.setChecked(True)
        layout.addWidget(self.metadata_check)

        self.overwrite_check = QCheckBox("Écraser les fichiers existants")
        layout.addWidget(self.overwrite_check)

        self.format_combo.currentIndexChanged.connect(self._format_changed)
        self.quality_slider.valueChanged.connect(
            lambda value: self.quality_label.setText(str(value))
        )
        self._format_changed()

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Dossier d'export", self.dir_edit.text())
        if chosen:
            self.dir_edit.setText(chosen)

    def _format_changed(self) -> None:
        fmt = self.format_combo.currentData()
        self.compression_combo.setEnabled(fmt is ExportFormat.TIFF)
        self.quality_slider.setEnabled(fmt is ExportFormat.JPEG)

    def settings(self) -> ExportSettings:
        return ExportSettings(
            fmt=self.format_combo.currentData(),
            tiff_compression=self.compression_combo.currentData(),
            jpeg_quality=self.quality_slider.value(),
            write_metadata=self.metadata_check.isChecked(),
            filename_pattern=self.pattern_edit.text() or "{n}",
            overwrite=self.overwrite_check.isChecked(),
        )

    def target_directory(self) -> Path:
        return Path(self.dir_edit.text().strip() or self.directory)

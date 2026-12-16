# PhotoScan

Application Linux de numérisation de photos papier sur scanner à plat (SANE) :
détection et séparation automatiques des photos posées sur le plateau,
visualisation individuelle, saisie de métadonnées, export archive.

## Fonctionnalités

- **Scan** du plateau complet via SANE (`scanimage`), résolution 150–2400 dpi, mode couleur ou niveaux de gris.
- **Détection et séparation automatiques** des photos (OpenCV) : seuillage adaptatif au fond du plateau (blanc ou noir), nettoyage morphologique, filtrage par taille/forme, redressement en perspective de chaque photo.
- **Fiche photo** : visualisation en grand, rotation, titre, date, lieu/ville/pays, coordonnées GPS, personnes, tags, description.
- **Recadrage manuel** (bouton « ✂ Recadrer… ») : tracez à la souris la zone à
  conserver si le découpage automatique ne convient pas ; « Restaurer le
  recadrage auto » revient au découpage d'origine.
- **Export archive** :
  - TIFF sans perte (compression LZW ou ZIP) — recommandé pour l'archivage ;
  - PNG sans perte ;
  - JPEG avec curseur de qualité (défaut 95, sans sous-échantillonnage chromatique à ≥ 90).
- **Métadonnées intégrées au fichier** (EXIF + IPTC + XMP via ExifTool), quel que soit le format choisi : titre, description, date de prise de vue, lieu, GPS, personnes et tags en mots-clés IPTC. Lisible par digiKam, Lightroom, etc.
- **Nommage à l'export** paramétrable avec les motifs `{titre}`, `{date}`, `{n}`.
- **Mode démo** : image de plateau simulée, pour tester détection et export sans scanner.

## Installation (Debian/Ubuntu)

```bash
sudo apt install sane-utils libimage-exiftool-perl
pip install .
```

Vérifiez que SANE voit votre scanner (`scanimage -L`) et que votre utilisateur a
accès au périphérique (groupe `scanner` ou règle udev).

## Utilisation

```bash
photoscan            # scanner avec SANE
photoscan --demo     # tester avec une image de plateau simulée
photoscan --image scan.png   # retraiter un scan existant
```

Workflow : **Scanner le plateau** → les photos détectées apparaissent dans la
colonne de gauche → cliquez sur une vignette, complétez la fiche (les saisies
sont conservées au changement de photo) → **Fichier > Exporter tout** (ou
« Exporter cette photo »).

## Limites connues

- La détection suppose un contraste suffisant entre les photos et le fond du
  plateau ; évitez les fonds de la même teinte que les bords des photos.
- Le lieu est enregistré en texte (IPTC) et en GPS si les coordonnées sont
  saisies ; le géocodage automatique n'est pas (encore) implémenté.
- ExifTool doit être installé pour écrire les métadonnées ; sans lui, l'export
  fonctionne mais les fichiers sortent sans métadonnées (un avertissement est
  affiché).

## Développement

```bash
pip install -e .[dev]
pytest
```

La détection est testée sur une image de plateau simulée (`photoscan/demo.py`)
et sur un plateau à fond noir ; les tests ExifTool sont sautés s'il est absent.

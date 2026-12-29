# SwissTools — Convertisseur de fichiers portable pour Windows

**SwissTools** est une application Windows autonome (`.exe` portable / package Microsoft Store MSIX, 100 % hors-ligne et sans installation) permettant de convertir, compresser, fusionner, découper et archiver vos fichiers par lots.

## Fonctionnalités prises en charge

- **Documents & Outils PDF avancés** :
  - `PDF` → `JPG`, `PNG`, `WebP`, `AVIF`, `TIFF`, `BMP`, `Word (.docx)`, `TXT`, `Markdown (.md)`, `HTML`
  - **Outils PDF** : fusionner plusieurs PDF, compresser un PDF (Léger / Équilibré / Fort), extraire certaines pages (`1-3, 5`), pivoter (`90°`, `180°`, `270°`)
  - `Word (.docx)` → `PDF` *(100 % autonome, sans Word ni LibreOffice)*, `TXT`, `Markdown (.md)`, `HTML`
  - `TXT` / `Markdown (.md)` / `HTML` ↔ `PDF`, `Word (.docx)`, `HTML`, `MD`, `TXT`
- **Photos iPhone & Images** :
  - `JPG`, `PNG`, `WebP`, **`HEIC/HEIF` (iPhone)**, **`AVIF`**, `BMP`, `ICO`, `TIFF`, `GIF` ↔ tous ces formats + `PDF`
  - Redimensionnement (`Max 1920 px`, `Max 1280 px`, `Max 800 px`, `75 %`, `50 %`), conversion **Noir & blanc**, fusion multi-images → 1 PDF
- **Archives** *(100 % local, protection Zip Slip intégrée)* :
  - **`ZIP`**, **`7-Zip (.7z)`** (`pyzipper`, `py7zr`) : extraction, conversion `ZIP` ↔ `7Z`, compression d'un lot de fichiers et **chiffrement / déchiffrement AES-256** (mot de passe)
- **Tableurs et données** :
  - `CSV` ↔ `Excel (.xlsx)` ↔ `JSON` → `HTML`, `PDF`, `TXT`
- **Audio & Vidéo** *(FFmpeg embarqué)* :
  - Vidéo : `MP4`, `MKV`, `WebM`, `AVI`, `MOV`, `GIF animé` + extraction audio (`MP3`, `WAV`, `OGG`, `FLAC`, `M4A`, `AAC`)
  - Audio : `MP3`, `WAV`, `OGG`, `FLAC`, `M4A`, `AAC`, `WMA`, `OPUS` ↔ `MP3`, `WAV`, `OGG`, `FLAC`, `M4A`, `AAC`

## Confidentialité & Sécurité

- Aucune connexion réseau, aucune télémétrie, aucun cloud (`QtNetwork` exclu, FFmpeg restreint au protocole `file`).
- Les originaux ne sont pas écrasés par défaut.
- Protection complète sur les archives : anti-Zip Slip, anti-bombe de décompression (limites taille/ratio/nombre de fichiers en streaming), blocage des symlinks, flux NTFS (`:`) et noms réservés Windows, effacement des temporaires déchiffrés.
- Protection anti-injection de formules CSV et nettoyage des balises actives HTML avant rendu PDF.

## Lancer depuis les sources

Prérequis : Windows 10/11 et Python 3.12.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src\swisstools\main.py
```

## Lancer les tests automatisés

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Recompiler `SwissTools.exe` et le package Microsoft Store MSIX

```powershell
.\.venv\Scripts\python.exe build_exe.py
.\.venv\Scripts\python.exe build_msix.py
```

- Microsoft Store : ID `9NN0DZ7ML4S1` *(une fois la certification approuvée : https://apps.microsoft.com/detail/9NN0DZ7ML4S1)*
- Guide de publication Store : [docs/GUIDE_MICROSOFT_STORE.md](docs/GUIDE_MICROSOFT_STORE.md)
- Politique de confidentialité : [docs/PRIVACY_POLICY.md](docs/PRIVACY_POLICY.md)

## Contribuer & Sécurité

- Pour contribuer au projet : [CONTRIBUTING.md](CONTRIBUTING.md)
- Pour signaler une faille de sécurité : [SECURITY.md](SECURITY.md)

## Licence

Ce projet est distribué sous licence **GNU Affero General Public License v3.0 (AGPL-3.0)** — voir [LICENSE](LICENSE).

Les avis de licence des bibliothèques open-source incluses (`PyMuPDF`, `pdf2docx`, `FFmpeg`, `PySide6-Essentials`, etc.) sont disponibles dans [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).

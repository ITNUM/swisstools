# Guide pas à pas — Publier SwissTools en Open Source (GitHub)

Ce guide explique comment ouvrir publiquement le code source de **SwissTools** proprement, en respectant les licences des bibliothèques embarquées et les bonnes pratiques open source.

Publier le code en open source répond à deux objectifs :
1. Partager le projet avec la communauté (retours, améliorations, transparence sur le fonctionnement 100 % hors-ligne).
2. Respecter les obligations des licences open source incluses dans les binaires distribués sur le Microsoft Store et en `.exe` portable (`PyMuPDF`, `pdf2docx`, `FFmpeg`, `PySide6`).

---

## 1. Choisir la bonne licence : **AGPL-3.0**

Votre application redistribue plusieurs bibliothèques sous licences *copyleft* listées dans `THIRD_PARTY_LICENSES.txt` :

| Bibliothèque | Licence | Conséquence |
| --- | --- | --- |
| **PyMuPDF** (MuPDF) | **AGPL v3** | Impose que l'œuvre combinée distribuée soit sous AGPL v3 *(sauf licence commerciale Artifex)* |
| **pdf2docx** | **GPL v3** | Compatible avec AGPL v3 |
| **FFmpeg** (`imageio-ffmpeg`) | **LGPL v2.1+ / GPL v2+** | Conserver l'avis de licence et l'accès au code |
| **PySide6-Essentials** (Qt 6) | **LGPL v3** | Conserver la liaison dynamique et l'avis de licence |
| **py7zr** | **LGPL v2.1+** | Conserver l'avis de licence |
| **Comfortaa** | **SIL OFL 1.1** | Conserver l'avis de licence de la police |
| Pillow, python-docx, openpyxl, pyzipper, Markdown, pillow-heif | **MIT / BSD-3-Clause** | Très permissives, conserver les avis |

### Recommandation
Publiez **SwissTools** sous **GNU Affero General Public License v3.0 (AGPL-3.0)** :
- C'est la licence compatible avec **PyMuPDF (AGPL v3)** et **pdf2docx (GPL v3)**.
- Ne choisissez **pas** MIT ou Apache-2.0 pour l'application complète distribuée avec `PyMuPDF` et `pdf2docx` sans avoir vérifié les obligations légales (ou sans licence commerciale PyMuPDF).
- Ajoutez un fichier `LICENSE` à la racine avec le texte officiel de la GPL/AGPL v3 (GitHub peut le générer automatiquement lors de la création du dépôt, ou vous pouvez copier le texte depuis https://www.gnu.org/licenses/agpl-3.0.txt).

> **Note :** Les licences GPL/AGPL vous demandent aussi de conserver `THIRD_PARTY_LICENSES.txt` dans le dépôt et dans les binaires distribués (c'est déjà fait dans `build_msix.py`).

---

## 2. Vérification préalable du projet (audit déjà effectué)

Un audit rapide du dépôt a été effectué :
- **Aucun secret ni clé API** détecté dans `src/`, `scripts/`, `docs/` ou `msix/`.
- **Chemins locaux (`C:\Users\faure`)** : présents uniquement dans `SwissTools.spec` et `__pycache__/*.pyc`, qui sont **déjà exclus** par `.gitignore`.
- **Dossiers lourds** : `.venv/`, `build/`, `dist/`, `.pytest_cache/` sont **déjà exclus** par `.gitignore`.
- **À décider concernant `msix/store_config.json`** :
  - Les valeurs `ITNUM.SwissTools`, `CN=5DA50511-F979-4A98-892D-1C50421B08E3` et `ITNUM` ne sont **pas des secrets** (elles sont publiques dans tout package `.msix`).
  - Vous pouvez donc les laisser telles quelles, ou les déplacer dans un fichier `msix/store_config.local.json` ignoré par Git et versionner un `msix/store_config.example.json` si vous préférez que les contributeurs utilisent leurs propres identifiants.
- **Vérification licences / assets** :
  - `assets/fonts/Comfortaa-*.ttf` : police sous SIL OFL 1.1 (ok pour GitHub).
  - `assets/logo_source.png` et `msix/Assets/` : assurez-vous d'avoir les droits sur le logo (et précisez dans `README.md` si le nom/logo **SwissTools** / **ITNUM** reste réservé ou couvert par la licence).

---

## 3. Fichiers recommandés avant la publication

À la racine (ou dans `docs/`) :

- **`LICENSE`** — texte complet de l'**AGPL-3.0**.
- **`README.md`** — déjà très bien rédigé ; pensez à ajouter :
  - un badge ou lien vers le **Microsoft Store** (`https://apps.microsoft.com/detail/9NN0DZ7ML4S1`),
  - une section **Licence** pointant vers `LICENSE` et `THIRD_PARTY_LICENSES.txt`,
  - une section **Installer depuis les sources** (`python -m venv .venv`, `pip install -r requirements.txt`, `python src/swisstools/main.py`),
  - 1 à 2 captures d'écran (`docs/screenshots/`).
- **`CONTRIBUTING.md`** — comment signaler un bug, lancer `pytest`, proposer une Pull Request et respecter le principe **100 % hors-ligne**.
- **`SECURITY.md`** — comment signaler une faille en privé (e-mail de contact ou *GitHub Private Vulnerability Reporting*) plutôt qu'en issue publique.
- **`docs/PRIVACY_POLICY.md`** — la politique de confidentialité (que vous pouvez héberger gratuitement via GitHub / GitHub Pages et lier dans Microsoft Partner Center).
- **`.gitignore` (vérification)** — contient déjà `.venv/`, `__pycache__/`, `*.py[cod]`, `build/`, `dist/`, `*.spec`, `.pytest_cache/`. Pensez éventuellement à ajouter `*.msix` et `*.exe` à la racine par sécurité (hors `assets/`).

---

## 4. Publier sur GitHub étape par étape

### Étape 1 — Installer Git *(non détecté actuellement sur ce PC)*
```powershell
winget install --id Git.Git -e
```
Fermez puis rouvrez PowerShell pour que `git` soit reconnu, puis configurez votre identité :
```powershell
git config --global user.name "Votre Nom ou ITNUM"
git config --global user.email "votre-email@exemple.com"
```

### Étape 2 — Créer le dépôt vide sur GitHub
1. Allez sur https://github.com/new.
2. Nom du dépôt : **`swisstools`** *(ou `SwissTools`)*.
3. Visibilité : commencez en **Private** le temps de relire le premier push *(ou directement **Public**)*.
4. **Ne cochez pas** « Add a README » ni « Add .gitignore » (ils existent déjà dans le projet).
5. Cliquez sur **Create repository**.

### Étape 3 — Initialiser Git et pousser le code
```powershell
cd C:\Users\faure\.gemini\antigravity\scratch\swisstools
git init -b main
git status
```
Relisez attentivement la liste affichée par `git status` : **aucun dossier `build/`, `dist/`, `.venv/`, `__pycache__/` ni fichier `SwissTools.spec` ou `.msix` ne doit apparaître.**

Puis validez et envoyez :
```powershell
git add .
git commit -m "Initial public release of SwissTools v1.1.0"
git remote add origin https://github.com/<VOTRE_PSEUDO>/swisstools.git
git push -u origin main
```

### Étape 4 — Créer le tag et la Release `v1.1.0`
```powershell
git tag -a v1.1.0 -m "SwissTools 1.1.0"
git push origin v1.1.0
```
Sur GitHub → **Releases → Draft a new release** :
- Sélectionnez le tag `v1.1.0`.
- Ajoutez un résumé des fonctionnalités et le lien Microsoft Store.
- *(Optionnel)* Joignez `dist\SwissTools.exe` et/ou son empreinte SHA-256 (`Get-FileHash dist\SwissTools.exe -Algorithm SHA256`).

### Étape 5 — Relire puis passer en **Public**
1. Sur GitHub, parcourez rapidement l'arborescence pour vérifier qu'aucun fichier indésirable n'a été poussé.
2. Dans **Settings → General → Danger Zone → Change repository visibility → Public**.
3. Activez **Issues** et **Private vulnerability reporting** (dans **Settings → Code security**).

---

## 5. Check-list finale

- [ ] `LICENSE` (AGPL-3.0) présent à la racine.
- [ ] `THIRD_PARTY_LICENSES.txt` présent à la racine et à jour.
- [ ] `README.md` mis à jour (licence, lien Microsoft Store, lancement depuis les sources, captures).
- [ ] `docs/PRIVACY_POLICY.md` ajouté (et URL renseignée dans Partner Center).
- [ ] `CONTRIBUTING.md` et `SECURITY.md` ajoutés.
- [ ] Aucun fichier temporaire, secret, `.venv/`, `build/`, `dist/` ou `*.spec` dans `git status`.
- [ ] Tests verts avant le tag : `.\.venv\Scripts\python.exe -m pytest -v`.
- [ ] Tag `v1.1.0` et Release publiés sur GitHub.

---

## 6. Idées pour la suite (optionnel)

- **GitHub Actions** : lancer automatiquement `pytest` à chaque Pull Request (`.github/workflows/tests.yml`).
- **Lien direct dans l'application** : ajouter un bouton « Code source / À propos » pointant vers le dépôt GitHub.
- **Synchroniser les dépendances** : nettoyer `requirements.txt` si certains paquets transitoires ne sont plus nécessaires, et vérifier que `THIRD_PARTY_LICENSES.txt` liste bien toutes les dépendances distribuées.
- **Alléger le `.msix`** : supprimer le doublon `ffmpeg` (`ffmpeg_bin\ffmpeg.exe` vs `imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe`) lors de la prochaine version.

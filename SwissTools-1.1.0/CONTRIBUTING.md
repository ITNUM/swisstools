# Contribuer à SwissTools

Merci de votre intérêt pour **SwissTools** ! Toutes les contributions (corrections de bugs, améliorations d'interface, tests, documentation) sont les bienvenues.

## Principes du projet

Avant de proposer une modification, gardez à l'esprit les règles fondamentales de SwissTools :

1. **100 % hors-ligne** : aucune connexion réseau, aucune télémétrie, aucun appel API externe (`PySide6.QtNetwork` est exclu du build).
2. **Confidentialité et sécurité** : ne pas écraser les fichiers originaux par défaut, conserver les protections sur les archives (anti-Zip Slip, anti-bombe de décompression, blocage des symlinks / flux NTFS / noms réservés Windows) et le protocole `file` restreint pour FFmpeg.
3. **Licence AGPL-3.0** : toute contribution est soumise à la licence du projet (`LICENSE`).

## Installer et lancer depuis les sources

Prérequis : **Windows 10/11** et **Python 3.12**.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src\swisstools\main.py
```

## Lancer les tests automatisés

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Vérifiez que tous les tests passent avant d'ouvrir une Pull Request.

## Compiler localement

- Exécutable portable : `.\.venv\Scripts\python.exe build_exe.py`
- Package MSIX (nécessite le Windows SDK) : `.\.venv\Scripts\python.exe build_msix.py`

## Signaler un bug ou proposer une fonctionnalité

Ouvrez une **Issue** sur GitHub en précisant :
- votre version de Windows et de SwissTools ;
- les formats de fichiers concernés (sans joindre de données sensibles) ;
- les étapes pour reproduire le problème et le message d'erreur éventuel.

*(Pour une faille de sécurité, merci de consulter `SECURITY.md` au lieu d'ouvrir une issue publique.)*

## Soumettre une Pull Request

1. Créez un *fork* du dépôt et une branche dédiée (`git checkout -b fix/ma-correction`).
2. Effectuez des changements ciblés et ajoutez/adaptez les tests dans `tests/` si pertinent.
3. Vérifiez que `pytest -v` est vert.
4. Ouvrez une Pull Request claire décrivant le changement.

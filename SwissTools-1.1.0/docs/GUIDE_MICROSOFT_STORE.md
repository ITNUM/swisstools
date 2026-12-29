# Guide pas à pas — Publier SwissTools sur le Microsoft Store (MSIX)

Ce guide explique comment empaqueter et publier **SwissTools** sur le Microsoft Store (gratuitement pour un compte développeur individuel) afin qu'il soit signé automatiquement par Microsoft et fonctionne sur tous les PC Windows 10 et Windows 11 sans aucun blocage Smart App Control / SmartScreen.

---

## Étape 1 — Créer votre compte développeur Microsoft (Gratuit — 0 €)

1. Rendez-vous sur https://storedeveloper.microsoft.com
2. Cliquez sur **Inscription / Register** et choisissez **Développeur individuel (Gratuit)**.
3. Vérifiez votre identité (pièce d'identité + selfie via smartphone — aucune carte bancaire requise).
4. Une fois validé, accédez à l'**Espace partenaires (Microsoft Partner Center)** → **Applications et jeux**.

---

## Étape 2 — Réserver le nom et récupérer vos identifiants

1. Cliquez sur **Nouveau produit → Package MSIX ou PWA**.
2. Réservez le nom **SwissTools** *(ou un nom disponible comme « SwissTools Convertisseur »)*.
3. Dans le menu gauche de votre produit : **Gestion de produit → Identité du produit**.
4. Copiez les 3 valeurs affichées par Microsoft :
   - **Package/Identity/Name** *(ex. `12345VotreNom.SwissTools`)*
   - **Package/Identity/Publisher** *(ex. `CN=XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX`)*
   - **Package/Properties/PublisherDisplayName** *(ex. `Prénom Nom`)*

---

## Étape 3 — Renseigner `msix/store_config.json`

Ouvrez le fichier `msix/store_config.json` et remplacez les 3 valeurs avec celles copiées à l'étape 2 :

```json
{
  "package_identity_name": "12345VotreNom.SwissTools",
  "publisher_cn": "CN=XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX",
  "publisher_display_name": "Votre Nom",
  "display_name": "SwissTools",
  "description": "Convertisseur de fichiers hors-ligne tout-en-un (PDF, Word, Images, Excel, CSV, JSON, Audio et Vidéo).",
  "version": "1.0.0.0"
}
```

> **Astuce :** À chaque future mise à jour, pensez à incrémenter `version` (ex. `1.0.1.0`, `1.1.0.0`).

---

## Étape 4 — Générer le package `.msix`

1. Assurez-vous d'avoir le Windows SDK (`makeappx.exe`) installé :
   ```powershell
   winget install --id Microsoft.WindowsSDK.10.0.26100 -e
   ```
2. Générez le package `.msix` en une seule commande :
   ```powershell
   .\.venv\Scripts\python.exe build_msix.py
   ```
3. Le fichier final est créé ici :
   `dist\SwissTools_1.0.0.0_x64.msix`

> **Pas besoin de signer vous-même ce `.msix` pour le Store :** Microsoft vérifie et signe automatiquement le package lors de la publication !

---

## Étape 5 — Soumettre sur le Microsoft Store

1. Dans Partner Center, ouvrez votre soumission et renseignez :
   - **Tarification et disponibilité** : Gratuit *(et choisissez **Public** ou **Lien direct uniquement** si vous souhaitez garder l'application privée pour vous et vos proches !)*
   - **Propriétés** : Catégorie *Utilitaires et outils*.
   - **Classifications d'âge** : remplissez le court questionnaire (Tout public / PEGI 3).
   - **Packages** : téléversez `dist\SwissTools_1.0.0.0_x64.msix`.
   - **Description du Store** : ajoutez le logo `msix/Assets/StoreListingLogo_300x300.png` et 1 à 2 captures d'écran de l'application.
   - **Notes pour la certification** : expliquez brièvement que l'application utilise `runFullTrust` pour lire/convertir localement les fichiers choisis par l'utilisateur via PyMuPDF, Pillow, python-docx, openpyxl et FFmpeg (100 % hors-ligne, aucune donnée envoyée sur Internet).
2. Cliquez sur **Soumettre au Store**. La validation prend généralement entre **12 h et 48 h**.

---

## Rappel licences open-source

Si vous distribuez **SwissTools** publiquement sur le Store, consultez `THIRD_PARTY_LICENSES.txt` et mettez le code source à disposition (par exemple sur un dépôt GitHub public) pour respecter les licences AGPL/GPL des bibliothèques incluses (`PyMuPDF`, `pdf2docx`, `FFmpeg`).

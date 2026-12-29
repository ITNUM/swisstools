# Politique de confidentialité — SwissTools

**Éditeur :** ITNUM  
**Dernière mise à jour :** 29 décembre 2026

> *English version below.*

## 1. Principe général
SwissTools est une application Windows de conversion et de manipulation de fichiers fonctionnant **100 % hors-ligne**. ITNUM **ne collecte, ne stocke, ne partage et ne vend aucune donnée personnelle** ni aucun fichier utilisateur.

## 2. Données collectées
**Aucune.** SwissTools :
- n'effectue aucune connexion Internet et n'envoie aucune donnée à des serveurs externes (le module réseau `QtNetwork` est exclu de l'application) ;
- ne contient aucun outil de télémétrie, d'analyse d'audience, de publicité ou de suivi ;
- ne nécessite ni compte utilisateur, ni authentification.

## 3. Accès et traitement des fichiers locaux
SwissTools accède uniquement aux fichiers et dossiers que vous sélectionnez explicitement (boîte de dialogue Windows ou glisser-déposer) afin d'effectuer les opérations demandées (conversion, compression, fusion, découpage, archivage/chiffrement local).
- Tout le traitement est réalisé localement sur votre ordinateur (y compris l'audio/vidéo via le binaire `ffmpeg.exe` embarqué, restreint au protocole local `file`).
- Les fichiers originaux ne sont pas écrasés par défaut.
- Les fichiers temporaires éventuellement créés lors d'une conversion ou extraction sont enregistrés localement dans le dossier temporaire de votre session Windows puis supprimés.

## 4. Partage avec des tiers
Aucune donnée n'est transmise à des tiers.

## 5. Sécurité
Les archives traitées localement bénéficient de protections contre les chemins malveillants (Zip Slip), les liens symboliques, les noms réservés Windows et les bombes de décompression. Le chiffrement d'archives (AES-256) est effectué intégralement en local ; aucun mot de passe n'est enregistré ni transmis.

## 6. Protection des enfants
L'application ne collecte aucune donnée personnelle et convient à tout public.

## 7. Modifications
Cette politique pourra être mise à jour si les fonctionnalités de l'application évoluent. La date de dernière mise à jour sera alors modifiée en haut de cette page.

## 8. Contact
Pour toute question relative à cette politique de confidentialité, merci d'ouvrir une **Issue** sur le dépôt GitHub public du projet **SwissTools** (aucune adresse e-mail personnelle n'est publiée).

---

# Privacy Policy — SwissTools

**Publisher:** ITNUM  
**Last updated:** December 29, 2026

## 1. Overview
SwissTools is a Windows file conversion and utility application that operates **100% offline**. ITNUM **does not collect, store, share, or sell any personal data** or user files.

## 2. Data Collection
**None.** SwissTools:
- makes no internet connections and sends no data to external servers (the `QtNetwork` module is excluded from the build);
- includes no telemetry, analytics, advertising, or tracking tools;
- requires no user account or sign-in.

## 3. Local File Access and Processing
SwissTools only accesses the files and folders you explicitly select (via standard Windows file dialogs or drag-and-drop) to perform the requested actions (conversion, compression, merging, splitting, archiving, or local encryption).
- All processing happens locally on your device (including audio/video processing via the bundled `ffmpeg.exe`, restricted to the local `file` protocol).
- Original files are not overwritten by default.
- Any temporary files created during conversion or extraction are stored locally in your user temp folder and cleaned up afterward.

## 4. Third-Party Sharing
No data is shared with third parties.

## 5. Security
Archive extraction includes local safeguards against path traversal (Zip Slip), symbolic links, reserved Windows filenames, and decompression bombs. AES-256 archive encryption is performed entirely offline; no passwords are stored or transmitted.

## 6. Children's Privacy
SwissTools does not collect any personal information and is safe for all ages.

## 7. Changes to This Policy
This policy may be updated if the application's features change. The "Last updated" date at the top of this page will be revised accordingly.

## 8. Contact
For any questions regarding this privacy policy, please open an **Issue** on the public **SwissTools** GitHub repository (no personal email address is published).

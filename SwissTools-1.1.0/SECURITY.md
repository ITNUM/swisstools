# Politique de sécurité — SwissTools

## Modèle de sécurité

SwissTools est conçu pour fonctionner **100 % hors-ligne** sur Windows :
- Aucun module réseau (`PySide6.QtNetwork` exclu du build).
- FFmpeg embarqué restreint au protocole local `file`.
- Protections lors de l'extraction d'archives : anti-Zip Slip, blocage des liens symboliques, flux NTFS (`:`) et noms réservés Windows, limites de taille/ratio/nombre de fichiers en streaming.
- Protection anti-injection de formules CSV et nettoyage des balises actives HTML avant rendu PDF.

## Versions prises en charge

| Version | Support sécurité |
| --- | --- |
| `1.1.x` | ✅ Prise en charge |
| `< 1.1.0` | ❌ Non prise en charge |

## Signaler une vulnérabilité

**Merci de ne pas ouvrir d'issue publique** pour un problème de sécurité.

Utilisez l'onglet **Security → Report a vulnerability** (*Private vulnerability reporting*) sur le dépôt GitHub du projet.

*(Aucune adresse e-mail personnelle n'est publiée.)*

Merci d'inclure :
- une description du problème et de son impact ;
- les étapes permettant de le reproduire ;
- la version de SwissTools et de Windows concernée.

Une réponse initiale vous sera apportée dans les meilleurs délais.

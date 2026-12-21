# Changelog

## v4.2.0
- **Firmware installé depuis l'appli** : *Réglages > Firmware de la box*. Un clic met la box à jour, ou programme une Arduino Nano neuve. Plus besoin de l'Arduino IDE.
- L'appli affiche la version du firmware de la box et prévient quand une mise à jour existe.
- Les deux bootloaders des Nano (récent et « Old Bootloader » des clones CH340) sont essayés tout seuls. Chaque envoi est relu et vérifié, et les réglages gardés dans la box sont conservés.
- Sécurités : pompe arrêtée avant l'envoi, puce contrôlée, refus d'écraser un autre produit AVIX (Wind, LightBox…), impossible de quitter l'appli pendant l'envoi.

## v4.1.0
- **Inverser le sens de la pompe** : interrupteur dans l'onglet *Pompe*, pour un moteur câblé à l'envers. Doses, amorçage, calibration et purge suivent le nouveau sens. Changer de sens arrête d'abord la pompe.
- Firmware **V2.1** : commande `INV:1/0` mémorisée dans la box. Le bouton du capot tourne dans le bon sens, la LED reste verte quand ça coule, et le débit réglé s'applique quel que soit le sens.
- Avec un firmware V2.0 ou plus ancien, l'appli inverse quand même et prévient que le bouton du capot garde l'ancien sens.
- Le tuto indique quoi faire si la boisson repart vers la canette.

## v4.0.0
- Logo AVIX et polices dans le style du logo (Barlow Condensed extra-grasse italique, embarquée).
- Interface entièrement refaite : tableau de bord clair, gros STOP toujours visible.
- **Tuto de démarrage** pas à pas (au premier lancement, relançable depuis le menu).
- **Détection automatique de la box** par échange avec le firmware, et reconnexion toute seule après un débranchement. Plus besoin de choisir un port COM.
- **Instance unique** : relancer l'appli ramène la fenêtre déjà ouverte.
- Volants, button boxes et manettes pris en compte **même quand le jeu est au premier plan**. Le bon périphérique est retenu, même si tu en as plusieurs.
- Touche clavier reconnue par sa position physique (AZERTY + Maj OK). Le hook clavier n'est posé que s'il sert.
- Bouton du capot affiché dans l'appli, débit réglable, amorçage (pompe tant qu'on maintient), purge avec temps d'attente.
- Hydratation : calibration en ml, compteur de la session et du jour, rappel « pense à boire ».
- Sécurités : pompe coupée à la connexion, à la déconnexion et à la fermeture, coupure à 20 s, gestion du redémarrage de la box.
- Diagnostic copiable pour le support, journal sur disque, réglages enregistrés sans risque de corruption (reprise des réglages de la v3).
- Correctif : la v3 communiquait à 115200 bauds alors que la doc indiquait 9600. Le firmware V2 est fourni dans `firmware/`.

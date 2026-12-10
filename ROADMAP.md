# Feuille de route de Lucarne

Lucarne affiche l'image d'une carte de capture HDMI-USB (MS2109 et semblables) avec le moins de retard possible, et
envoie son son vers la sortie audio choisie (casque Bluetooth, haut-parleurs, dock…).

## Versions publiées

- [x] 0.1.0 : regarder et entendre en un clic (mpv faible latence, pw-loopback, test de vitesse, paquet)
- [x] 0.2.0 : capture d'image, enregistrement brut puis compressé par Gagarine, mesure du retard réel (mire)
- [x] 0.3.0 : enregistrement compressé en direct, choix des dossiers des captures et des vidéos
- [x] 0.3.1 : son en FLAC dans du Matroska, recalé sur ses heures à la compression

## Phase 5 — 0.4.0 : volume et réglages du son (en cours)

- [x] Volume et coupure du son en direct sur le flux de `pw-loopback` (`pactl`), mémorisés
- [x] Rangée « Volume » (curseur 0 à 150 %, bouton couper) dans la section Son
- [x] Touches M, 9 et 0 dans la fenêtre de l'image, volume affiché sur l'image
- [x] Tests unitaires, rendu de la fenêtre sous Xvfb, README, CHANGELOG, page de manuel
- [x] Release 0.4.0 : tag, release GitHub, dépôt APT
- [ ] Installation sur lp-work

## Plus tard

Rien de prévu.

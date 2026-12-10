# Feuille de route de Lucarne

Lucarne affiche l'image d'une carte de capture HDMI-USB (MS2109, MS2130 et semblables) avec le moins de retard
possible, et envoie son son vers la sortie audio choisie (casque Bluetooth, haut-parleurs, dock…).

## Versions publiées

- [x] 0.1.0 : regarder et entendre en un clic (mpv faible latence, pw-loopback, test de vitesse, paquet)
- [x] 0.2.0 : capture d'image, enregistrement brut puis compressé par Gagarine, mesure du retard réel (mire)
- [x] 0.3.0 : enregistrement compressé en direct, choix des dossiers des captures et des vidéos
- [x] 0.3.1 : son en FLAC dans du Matroska, recalé sur ses heures à la compression
- [x] 0.4.0 : volume et coupure du son en direct, mémorisés (curseur, bouton, touches M, 9, 0)
- [x] 0.4.1 : pavé numérique, molette et touches multimédia règlent le volume de Lucarne
- [x] 0.5.0 : carte MS2130 en USB 3, choix automatique du meilleur mode, image YUYV compressée en direct
- [x] 0.6.0 : barre de titre sur la fenêtre de l'image hors plein écran
- [x] 0.7.0 : retard minimal (rendu et présentation rapides, profil Performance, mode console DRM/VRR)
- [x] 0.8.0 : écran dédié (bail DRM auprès de GNOME, image par KMS sur l'écran choisi)
- [x] 0.8.1 : écran dédié réparé (image visible, retour au bureau), essayé avec la MS2130 et la PS5
- [x] 0.9.0 : informations sur l'image (images par seconde, perdues, retard mesuré), touche I et réglage
- [x] 0.9.1 : écran dédié, une seule disposition principale remise (plus de repli sur mpv)

## Plus tard

- [ ] Informations sur l'écran dédié (calque GStreamer)
- [ ] Mesurer le retard de l'écran dédié (mire filmée)
- [ ] Refaire l'essai d'enregistrement YUYV 1080p60 avec la vraie MS2130 (charge du relais Python)

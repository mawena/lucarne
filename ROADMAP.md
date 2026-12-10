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

## 0.5.0 : carte MS2130 en USB 3 (en cours)

- [x] Lire les caps v4l2src (tailles en listes) et ignorer les doublons DMABuf ; vraies caps MS2130 dans les tests
- [x] Choix automatique : plus grande résolution qui tient sa cadence, à moins d'une image du plus rapide (YUYV
  préféré à résolution égale) : YUYV 1080p60 sur la MS2130, MJPEG 1080p60 sur la MS2109
- [x] Débit, textes Go/h et garde-fous de place libre calculés selon le mode
- [x] Image brute (YUYV) toujours compressée en direct
- [x] Compression en direct de l'image brute à 250 Mo/s vérifiée sur lp-work (source YUYV 1080p60 de synthèse :
  VA-API avec conversion sur la puce, réserve selon le débit, tubes de 1 Mio), capture S en YUYV
- [ ] Release 0.5.0 (paquet, dépôt APT)

## Plus tard

- [ ] Refaire l'essai d'enregistrement YUYV 1080p60 avec la vraie MS2130 (charge du relais Python)

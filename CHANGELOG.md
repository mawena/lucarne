# Journal des modifications

Toutes les modifications notables de Lucarne sont consignées ici.
Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versions : [SemVer](https://semver.org/lang/fr/).

## [0.9.1] - 2026-12-10

### Corrigé
- Écran dédié : il ne retombait plus sur la fenêtre mpv quand une ancienne disposition sauvegardée comptait
  deux écrans principaux (« Config contains multiple primary logical monitors »). Un seul principal est
  désormais gardé, et une sauvegarde refusée par GNOME est oubliée au lieu de faire échouer le lancement.

## [0.9.0] - 2026-12-10

### Ajouté
- Informations par-dessus l'image : mode de la carte, images par seconde reçues, rafraîchissement de l'écran,
  images perdues, retard mesuré. Touche `I` dans l'image (fenêtre et `lucarne --console`) ou réglage
  « Informations sur l'image » ; le choix est gardé (`infos`).

## [0.8.1] - 2026-12-10

### Corrigé
- Écran dédié : l'écran restait noir. L'image est convertie en BGRx (le plan loué refuse le YUYV) et un premier
  affichage bref amorce l'écran (le tout premier `kmssink` sur un écran loué ne pose aucune image).
- Écran dédié : à l'arrêt, le Dell pouvait rester noir et hors du bureau ; Lucarne attend désormais que GNOME
  ait repris l'écran avant de rétablir la disposition.

## [0.8.0] - 2026-12-10

### Ajouté
- Écran dédié `lucarne --ecran-dedie` : un écran est réservé auprès de GNOME (bail DRM, `wp_drm_lease_device_v1`)
  et l'image de la carte y passe directement par KMS (GStreamer `kmssink`), sans compositeur, pendant que le bureau
  continue sur les autres écrans. Lucarne demande quel écran utiliser ; `--ecran`, `--lister`, `--retablir`.
- Menu « Sur un écran dédié… » dans la fenêtre : choix de l'écran (le dernier est retenu), bouton Arrêter.

## [0.7.0] - 2026-12-10

### Ajouté
- Mode console `lucarne --console` : hors du bureau (Ctrl+Alt+F3), mpv affiche directement par DRM/KMS, sans
  compositeur, avec la fréquence variable (VRR) si l'écran la gère et sans synchronisation verticale.
- Profil Performance du système tenu pendant la lecture (power-profiles-daemon), retiré à l'arrêt ; réglage
  « Mode performance pendant la lecture ».
- Réglage « Barre de titre en fenêtre » : désactivé, l'image reste en Wayland direct, sans XWayland.

### Modifié
- Rendu de mpv réduit au plus rapide (bilinéaire, sans tramage, débandage ni calcul HDR) ; présentation en
  `mailbox`, sans synchronisation verticale côté mpv, contenu signalé comme un jeu au compositeur.

## [0.6.0] - 2026-12-10

### Ajouté
- Barre de titre sur la fenêtre de l'image quand elle n'est pas en plein écran, comme les applications GTK d'Ubuntu
  (titre, réduire, agrandir, fermer). Sous GNOME en Wayland, mpv passe pour cela par XWayland, qui reçoit la barre
  de GNOME ; en plein écran au lancement, il reste en Wayland, le chemin le plus court vers l'écran.

## [0.5.0] - 2026-12-10

### Ajouté
- Prise en charge de la carte MS2130 (USB 3) : ses 22 modes à 60 i/s, en MJPEG et en YUYV non compressé. Les caps
  de `v4l2src` qui regroupent les tailles en listes (`width={ a, b }`) sont lues, les doublons DMABuf ignorés.
- Enregistrement de l'image non compressée (YUYV) : toujours compressée en direct en H.264, jamais écrite brute
  (≈ 834 Go par heure en 1080p60).

### Modifié
- Choix automatique du mode après le test : la plus grande résolution qui tient sa cadence et dont le retard ne
  dépasse pas celui du mode le plus rapide de plus d'une image ; à résolution égale, YUYV passe avant MJPEG.
  Résultat : YUYV 1080p60 sur la MS2130, MJPEG 1080p60 sur la MS2109.
- Compression en direct : l'image YUYV est convertie en NV12 par la puce graphique (VA-API), trois fois moins de
  processeur ; réserve en mémoire de 4 s de débit (1 Gio au plus) pour l'image brute ; tubes agrandis à 1 Mio.
- Sans test, le mode par défaut est la cadence la plus haute puis la plus grande résolution.
- Débit, textes en Go par heure et garde-fous de place libre (départ et arrêt) calculés selon le mode choisi.

## [0.4.1] - 2026-12-10

### Corrigé
- Les touches de volume que mpv traitait lui-même (`/` et `*` du pavé numérique, molette, touches de volume et de
  coupure du clavier) ne changeaient que le volume de mpv, qui ne joue aucun son : le son de la carte continuait.
  Elles règlent maintenant le volume de Lucarne, comme `ç` et `à` (touches 9 et 0 sans Maj en AZERTY).

## [0.4.0] - 2026-12-10

### Ajouté
- Rangée **Volume** dans la section Son : un curseur de 0 à 150 % et un bouton pour couper le son. Le réglage
  s'applique en direct au seul flux de Lucarne (le flux de lecture de `pw-loopback`, réglé par `pactl`), sans
  relancer la capture ni toucher au volume de la sortie. Il est gardé d'un lancement à l'autre et suit les
  changements de sortie ou de tampon.
- Touches dans la fenêtre de l'image : `M` coupe ou remet le son, `9` et `0` (ou `/` et `*` du pavé numérique)
  baissent et montent le volume de 5 % ; le nouveau volume s'affiche un instant sur l'image.

## [0.3.1] - 2026-11-25

### Corrigé
- Son recalé sur les longs enregistrements : le son de la carte est enregistré en FLAC dans du Matroska (`.mka`),
  qui garde l'heure de chaque morceau, et la compression le recale sur ces heures (`aresample=async=1000`,
  `first_pts=0`, décalage de départ par `-itsoffset`). Les échantillons perdus quand le PC est chargé sont comblés et
  la dérive entre l'horloge de la carte et celle du PC est rattrapée en étirant ou serrant le son (≈ 2 % au plus,
  inaudible). Essai : un trou d'une seconde dans le son est comblé (9,8 s de son au lieu de 9,0 s, image de 10 s
  moins 0,2 s de décalage). Auparavant, le son se décalait pour toute la suite de l'enregistrement.

## [0.3.0] - 2026-11-25

### Ajouté
- Réglage **Manière d'enregistrer** : « Brut, puis compressé » (comportement 0.2.0, par défaut) ou « Compressé en
  direct ». En direct, mpv écrit le MJPEG dans une file nommée, Lucarne la vide dans deux fils sans jamais faire
  attendre mpv (réserve en mémoire jusqu'à 512 Mo ; au-delà l'enregistrement s'arrête mais l'image continue) et la
  passe à ffmpeg, qui compresse en H.264 en direct (VA-API, sinon x264 `ultrafast`), hors file Gagarine car en temps
  réel. Le son reste en FLAC ; à l'arrêt, image copiée telle quelle et son AAC réunis en MP4 en quelques secondes
  (par la file Gagarine). Essai réel : 8 s de 1080p60 → 1,5 Mo, image et son de même durée. Environ 2 à 4 Go/h au
  lieu de 24 à 70 Go/h.
- Choix des dossiers : **Dossier des captures** et **Dossier des vidéos**, bouton **Changer…** (sélecteur de
  dossier) et bouton de retour au dossier par défaut.
- Réglages `enregistrement_direct`, `dossier_images`, `dossier_videos` (vide = `<Images>/Lucarne`,
  `<Vidéos>/Lucarne`).

## [0.2.0] - 2026-11-25

### Ajouté
- Capture d'image : bouton **Capturer** ou touche `S` dans la fenêtre de mpv, PNG dans `~/Images/Lucarne`
  (`Lucarne AAAA-MM-JJ HH-MM-SS.png`), par la prise de commande de mpv (`--input-ipc-server`).
- Enregistrement : bouton ou touche `R`. mpv copie le flux MJPEG brut (rien de plus sur l'image) et GStreamer
  enregistre le son de la carte en FLAC, dans `~/Vidéos/Lucarne/brut/` (environ 24 Go/h en 720×480, 70 Go/h en 1080p) ;
  arrêt automatique sous 2 Go libres, refus de démarrer sous 4 Go.
- Compression à l'arrêt : `systemd-run --user` lance `lucarne --compresser <description.json>`, qui passe ffmpeg par la
  file Gagarine (priorité de fond) : H.264 VA-API (sinon x264) et AAC vers `~/Vidéos/Lucarne/<nom>.mp4`, suppression
  du brut, notification du bureau. Son calé sur l'image (décalage mesuré).
- Bruts restés en attente relancés au démarrage ; en cas d'échec, brut gardé, erreur notée dans le `.json`, relance
  manuelle par `lucarne --compresser`.
- Retard réel : rangée **Retard réel** (section Image). Une mire (carré noir/blanc sur fond gris, toutes les 0,4 s,
  sans danger pour l'épilepsie) s'affiche une dizaine de secondes en plein écran sur la sortie HDMI branchée sur la
  carte ; résultat = retard de la carte (médiane) + décodage + un rafraîchissement d'écran = retard total. Gardé dans
  les réglages (`retards`, `ecran_mire`). `Échap` arrête la mire.
- Dépendances : `ffmpeg`, `gstreamer1.0-pulseaudio`.

## [0.1.0] - 2026-11-25

### Ajouté
- Fenêtre GTK 4 / libadwaita : carte, mode, plein écran, son de la carte, sortie, tampon du son, bouton
  Regarder / Arrêter.
- Image par mpv réglé pour la latence minimale (`--untimed`, profil `low-latency`, pas de cache, une image d'avance
  côté carte graphique, décodage logiciel sur un fil).
- Son par `pw-loopback`, directement de la carte vers la sortie choisie ; changement de sortie ou de tampon pendant
  la lecture.
- Test de vitesse : cadence réelle, attente et décodage mesurés pour chaque mode ; mode Automatique sur le plus
  rapide (à 1 ms près, la plus grande résolution) ; résultats gardés par carte.
- Son de la carte trouvé par l'appareil USB commun à l'image et au son.
- Suivi en direct des cartes (moniteur GStreamer) et des sources et sorties audio (`pactl subscribe`).
- Alerte quand la sortie est en Bluetooth (environ 200 ms de retard sur le son).
- Réglages gardés dans `~/.config/lucarne/reglages.json`.
- Paquet `.deb` (lanceur de bureau, icônes, metainfo).

[0.5.0]: https://github.com/mawena/lucarne/releases/tag/v0.5.0
[0.4.1]: https://github.com/mawena/lucarne/releases/tag/v0.4.1
[0.4.0]: https://github.com/mawena/lucarne/releases/tag/v0.4.0
[0.3.1]: https://github.com/mawena/lucarne/releases/tag/v0.3.1
[0.3.0]: https://github.com/mawena/lucarne/releases/tag/v0.3.0
[0.2.0]: https://github.com/mawena/lucarne/releases/tag/v0.2.0
[0.1.0]: https://github.com/mawena/lucarne/releases/tag/v0.1.0

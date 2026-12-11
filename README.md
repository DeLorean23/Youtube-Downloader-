<p align="center"><img src="icon.png" width="96" alt=""></p>

# Youtube Downloader

Programm für **Windows und Linux** zum Herunterladen von YouTube-Videos – mit denselben Download-Funktionen wie die App **DeLorean Tube**.
Sprache im Programm umschaltbar: **Deutsch, English, Italiano, Français, Español, Português, Nederlands, Polski, Čeština, Türkçe, Русский, Українська**.

## Download

- 🪟 **Windows:** [Youtube-Downloader.exe](https://github.com/DeLorean23/Youtube-Downloader-/releases/latest/download/Youtube-Downloader.exe) – Windows 10 und 11 (64-bit), keine Installation nötig
- 🐧 **Linux:** [Youtube-Downloader-x86_64.AppImage](https://github.com/DeLorean23/Youtube-Downloader-/releases/latest/download/Youtube-Downloader-x86_64.AppImage) – z. B. Ubuntu 22.04 oder neuer, Linux Mint 21 oder neuer, Debian 12, Fedora

## Funktionen

- **Audio (MP3)** mit Cover-Bild, Titel und Künstler
- **Video (MP4)** mit Auswahl der Auflösung (mit ungefährer Dateigröße)
- **Tonspur auswählen**, wenn ein Video oder Film mehrere Sprachen hat (Originalton ist vorausgewählt)
- **Kapitel als einzelne MP3s** – jedes Kapitel eine eigene Datei mit Cover und Titelnummer
- **Nur einen Abschnitt (von–bis)** als MP3 oder MP4, z. B. für Klingeltöne
- **Ganze Playlist** als MP3 oder MP4 – vorher mit **Haken** auswählen, welche Videos du willst (am Anfang sind alle ausgewählt)
- **YouTube-Suche** im eigenen Fenster mit **kleinem Video-Player** (ohne Werbung) und „Herunterladen …“
- **Rechtsklick** im Link-Feld: Einfügen, Kopieren, Ausschneiden, Alles markieren
- Download-Liste mit Ladebalken und %-Anzeige, Abbrechen jederzeit möglich
- Speicherort frei wählbar (Standard: `Downloads/Youtube Downloader`)
- Knopf **Update**, falls YouTube etwas ändert

## So geht's

1. Programm starten. Beim **ersten Start** lädt es einmalig seine Hilfsprogramme und den Player herunter (unten steht der Fortschritt).
2. YouTube-Link kopieren und auf **Einfügen** klicken (oder Rechtsklick → Einfügen, dann **Laden**) – oder oben über **YouTube-Suche** ein Video suchen.
3. Art auswählen (MP3, MP4 mit Auflösung, Kapitel oder Abschnitt, ggf. Tonspur) und **Herunterladen**.
4. Mit **Ordner öffnen** die fertigen Dateien ansehen. Doppelklick auf einen fertigen Download öffnet seinen Ordner.

**Windows:** Falls beim ersten Start „Der Computer wurde durch Windows geschützt“ kommt:
**Weitere Informationen → Trotzdem ausführen**. Das kommt bei Programmen ohne gekaufte Signatur.

**Linux:** Die AppImage-Datei einmal ausführbar machen (Rechtsklick → Eigenschaften → „Als Programm ausführen“ erlauben,
oder im Terminal `chmod +x Youtube-Downloader-x86_64.AppImage`) und dann doppelklicken.

Wenn Downloads plötzlich nicht mehr gehen: auf **Update** klicken.

---

**English:** Windows and Linux program to download YouTube videos as MP3 (with cover) or MP4 (choose resolution), chapters as separate MP3s,
a section (from–to) or whole playlists (tick which videos you want), choose the audio track, YouTube search with a small player.
12 languages – switch at the top right.

**Italiano:** Programma per Windows e Linux per scaricare video di YouTube come MP3 (con copertina) o MP4 (scegli la risoluzione),
capitoli come MP3 separati, una parte (da–a) o intere playlist (scegli i video con la spunta), traccia audio a scelta,
ricerca su YouTube con piccolo player. 12 lingue – si cambiano in alto a destra.

## Verwendete freie Programme

[yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org), [Deno](https://deno.com), [mpv](https://mpv.io), Python, Pillow

Created by DeLorean23

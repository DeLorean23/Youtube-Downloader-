# -*- coding: utf-8 -*-
"""
Selbsttest (nur für den automatischen Test auf GitHub): bedient die echte Oberfläche,
lädt eine erzeugte Testdatei in allen Arten herunter, prüft die Ergebnisse und macht Bildschirmfotos.
Created by DeLorean23
"""
import json
import os
import subprocess
import threading
import time
import traceback

import core

TEST_CHAPTERS = [
    {"start": 0.0, "end": 6.0, "title": "Intro"},
    {"start": 6.0, "end": 13.0, "title": "Teil Zwei – Über Äpfel"},
    {"start": 13.0, "end": 20.0, "title": "Ende/Schluss"},
]


def start(app, out):
    os.makedirs(out, exist_ok=True)
    threading.Thread(target=_run, args=(app, out), daemon=True).start()


def _ui(app, fn, *a):
    """fn im Oberflächen-Thread ausführen und Ergebnis zurückgeben."""
    box = {}
    ev = threading.Event()

    def call():
        try:
            box["r"] = fn(*a)
        except Exception as e:  # noqa
            box["e"] = e
        ev.set()

    app.root.after(0, call)
    ev.wait(60)
    if "e" in box:
        raise box["e"]
    return box.get("r")


def _shot(app, out, name):
    def grab():
        app.root.deiconify()
        app.root.lift()
        app.root.attributes("-topmost", True)
        app.root.update()
        return (app.root.winfo_rootx(), app.root.winfo_rooty(), app.root.winfo_width(), app.root.winfo_height())

    time.sleep(0.8)
    x, y, w, h = _ui(app, grab)
    time.sleep(0.8)
    try:
        from PIL import ImageGrab
        ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(os.path.join(out, name + ".png"))
    except Exception as e:
        with open(os.path.join(out, "screenshot-fehler.txt"), "a", encoding="utf-8") as f:
            f.write("%s: %s\n" % (name, e))


def _wait(cond, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.5)
    return False


def _probe(tools, path):
    r = core.run_hidden([tools.ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                         path], timeout=60)
    try:
        return json.loads(r.stdout)
    except Exception:
        return {}


def _summary(tools, path):
    d = _probe(tools, path)
    fmt = d.get("format", {})
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    streams = d.get("streams", [])
    return {
        "datei": os.path.relpath(path),
        "dauer": round(float(fmt.get("duration") or 0), 2),
        "codecs": [s.get("codec_name") for s in streams],
        "cover": any(s.get("disposition", {}).get("attached_pic") for s in streams),
        "tags": {k: tags.get(k) for k in ("title", "artist", "album", "track") if tags.get(k)},
    }


def _run(app, out):
    log = open(os.path.join(out, "selbsttest.txt"), "w", encoding="utf-8")
    ok = True

    def say(*a):
        line = " ".join(str(x) for x in a)
        log.write(line + "\n")
        log.flush()

    def check(cond, text):
        nonlocal ok
        say(("OK    " if cond else "FEHLER ") + text)
        if not cond:
            ok = False

    try:
        say("Warte auf Einrichtung (yt-dlp, ffmpeg, deno) …")
        _shot(app, out, "00-start")
        ready = _wait(lambda: app.ready or app.setup_failed, 20 * 60) and app.ready
        check(ready, "Einrichtung fertig %s" % (app.setup_failed or ""))
        if not ready:
            raise RuntimeError("Einrichtung nicht fertig")
        for k, v in app.tools.versions().items():
            say("  %s: %s" % (k, v))

        # Testvideo mit ffmpeg erzeugen
        test_dir = os.path.join(out, "testquelle")
        os.makedirs(test_dir, exist_ok=True)
        src = os.path.join(test_dir, "Testvideo.mp4")
        r = core.run_hidden([app.tools.ffmpeg, "-y", "-v", "error",
                             "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=20",
                             "-f", "lavfi", "-i", "sine=frequency=440:duration=20:sample_rate=44100",
                             "-c:v", "libx264", "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                             "-movflags", "+faststart", "-shortest", src], timeout=300)
        check(r.returncode == 0 and os.path.isfile(src), "Testvideo erzeugt")
        # über einen kleinen Webserver ausliefern (wie eine echte Video-Adresse)
        import functools
        import http.server
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a, **k):  # Fenster-Programm hat keine Konsole
                pass

        handler = functools.partial(Quiet, directory=test_dir)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        file_url = "http://127.0.0.1:%d/Testvideo.mp4" % srv.server_address[1]

        dl = os.path.join(out, "downloads")

        def set_outdir():
            app.outdir = dl
            app.folder_var.set(dl)

        _ui(app, set_outdir)

        # Link laden wie ein Nutzer
        _ui(app, app.url_var.set, file_url)
        _ui(app, app.on_load)
        _wait(lambda: app.info is not None or app.load_error, 180)
        check(app.info is not None and app.info.get("type") == "video", "Video-Infos geladen %s" % (app.load_error or ""))
        if app.info is None:
            raise RuntimeError("keine Infos")
        say("  Auflösungen:", app.info.get("resolutions"))

        def with_chapters():
            info = dict(app.info)
            info["title"] = "Testvideo"
            info["uploader"] = "DeLorean23"
            info["chapters"] = TEST_CHAPTERS
            app.show_info(info)

        _ui(app, with_chapters)
        _shot(app, out, "01-video-deutsch")
        for idx, name in ((1, "02-video-englisch"), (2, "03-video-italienisch"), (0, None)):
            _ui(app, app.lang_box.current, idx)
            _ui(app, app.on_lang)
            if name:
                _shot(app, out, name)

        def queue(mode, frm=None, to=None, sfmt=None):
            app.opt["mode"].set(mode)
            if frm is not None:
                app.opt["from"].set(frm)
                app.opt["to"].set(to)
                app.opt["sfmt"].set(sfmt)
            app._mode_changed()
            app.on_download()

        _ui(app, queue, "mp3")
        _ui(app, queue, "mp4")
        _ui(app, queue, "chapters")
        _ui(app, queue, "section", "0:05", "0:12", "mp3")
        _ui(app, queue, "section", "0:03", "0:09", "mp4")

        def playlist():
            app.show_info({"type": "playlist", "title": "Test Liste", "uploader": "DeLorean23", "thumbnail": None,
                           "entries": [{"url": file_url, "title": "Eins"}, {"url": file_url, "title": "Zwei"}]})

        _ui(app, playlist)
        _shot(app, out, "04-playlist")
        _ui(app, queue, "mp3")
        _shot(app, out, "05-warteschlange-laeuft")
        finished = _wait(lambda: all(j.state not in ("waiting", "running") for j in app.jobs), 15 * 60)
        check(finished, "alle Downloads beendet")
        time.sleep(1)
        _shot(app, out, "06-warteschlange-fertig")
        for j in app.jobs:
            check(j.state == "done", "Download %s (%s): %s %s" % (j.title, j.kind, j.state, j.error[:500]))

        # Ergebnisse prüfen
        files = []
        for root, _d, names in os.walk(dl):
            for n in names:
                files.append(os.path.join(root, n))
        info = {os.path.relpath(f, dl): _summary(app.tools, f) for f in files}
        with open(os.path.join(out, "dateien.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=1)
        get = lambda name: info.get(name.replace("/", os.sep))
        near = lambda a, b, tol: a is not None and abs(a - b) <= tol

        m = get("Testvideo.mp3")
        check(m and "mp3" in m["codecs"] and near(m["dauer"], 20, 1), "MP3 ganz: %s" % m)
        m = get("Testvideo.mp4")
        check(m and "h264" in m["codecs"] and "aac" in m["codecs"] and near(m["dauer"], 20, 1), "MP4 ganz: %s" % m)
        chap = [get("Testvideo/01 - Intro.mp3"), get("Testvideo/02 - Teil Zwei – Über Äpfel.mp3"),
                get("Testvideo/03 - Ende_Schluss.mp3")]
        for i, (c, want) in enumerate(zip(chap, (6, 7, 7)), 1):
            check(c and near(c["dauer"], want, 0.6) and c["tags"].get("track", "").startswith("%d/3" % i)
                  and c["tags"].get("album") == "Testvideo", "Kapitel %d: %s" % (i, c))
        sec = [v for k, v in info.items() if k.startswith("Testvideo (0.05-0.12)") and k.endswith(".mp3")]
        check(sec and near(sec[0]["dauer"], 7, 1.0), "Abschnitt MP3 0:05–0:12: %s" % sec)
        sec = [v for k, v in info.items() if k.startswith("Testvideo (0.03-0.09)") and k.endswith(".mp4")]
        check(sec and near(sec[0]["dauer"], 6, 1.5), "Abschnitt MP4 0:03–0:09: %s" % sec)
        for n, title in ((1, "Eins"), (2, "Zwei")):
            p = [v for k, v in info.items() if k.startswith("Test Liste" + os.sep + "%02d - " % n)]
            check(p and p[0]["tags"].get("album") == "Test Liste" and p[0]["tags"].get("track", "").startswith(str(n)),
                  "Playlist Titel %d: %s" % (n, p))
        leftovers = [k for k in info if os.sep + ".ytd-" in os.sep + k or k.endswith(".part")]
        check(not leftovers, "keine Reste von Zwischendateien: %s" % leftovers)

        # Kapitel-Trennung mit Cover-Bild
        cdir = os.path.join(out, "covertest")
        os.makedirs(cdir, exist_ok=True)
        cmp3 = os.path.join(cdir, "mitcover.mp3")
        cjpg = os.path.join(cdir, "cover.jpg")
        core.run_hidden([app.tools.ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=480x360",
                         "-frames:v", "1", cjpg], timeout=60)
        core.run_hidden([app.tools.ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "sine=duration=10", "-i", cjpg,
                         "-map", "0:a", "-map", "1:v", "-c:a", "libmp3lame", "-c:v", "copy", "-id3v2_version", "3",
                         "-disposition:v", "attached_pic", cmp3], timeout=60)
        parts = core.split_chapters(app.tools, cmp3, [{"start": 0, "end": 4, "title": "A"},
                                                      {"start": 4, "end": None, "title": "B"}],
                                    "Cover Test", "DeLorean23", os.path.join(cdir, "teile"))
        sums = [_summary(app.tools, p) for p in parts]
        check(len(sums) == 2 and all(x["cover"] for x in sums) and near(sums[1]["dauer"], 6, 0.6),
              "Kapitel mit Cover: %s" % sums)

        # Echtes YouTube (GitHub-Server werden oft gesperrt – nur zur Info)
        say("")
        say("YouTube-Versuch (nur Info, GitHub wird oft gesperrt):")
        try:
            yi = core.get_info(app.tools, "https://www.youtube.com/watch?v=jNQXAC9IVRw", False)
            say("  Infos OK:", yi["title"], "Auflösungen:", [h for h, _ in yi["resolutions"]])
            j = core.Job(yi["url"], yi["title"], "mp3", os.path.join(out, "youtube"))
            core.run_job(j, app.tools, lambda job: None)
            say("  MP3 OK:", [_summary(app.tools, f) for f in j.files])
        except Exception as e:
            say("  nicht möglich:", str(e)[:500])
    except Exception:
        ok = False
        say("ABBRUCH:\n" + traceback.format_exc())
    say("")
    say("ERGEBNIS: " + ("ALLES OK" if ok else "FEHLER"))
    log.close()
    with open(os.path.join(out, "ergebnis.txt"), "w") as f:
        f.write("OK" if ok else "FEHLER")
    app.root.after(0, app.root.destroy)
    time.sleep(3)
    os._exit(0 if ok else 1)

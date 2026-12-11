# -*- coding: utf-8 -*-
"""
Youtube Downloader – Technik ohne Oberfläche:
Hilfsprogramme einrichten (yt-dlp, ffmpeg, deno), Video-Infos laden, Downloads ausführen.
Created by DeLorean23
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile

IS_WIN = sys.platform.startswith("win")
NO_WINDOW = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW

APP_NAME = "Youtube Downloader"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) YoutubeDownloader/1.0"


def data_dir():
    if IS_WIN:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    d = os.path.join(base, APP_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def settings_path():
    return os.path.join(data_dir(), "settings.json")


def load_settings():
    try:
        with open(settings_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(s):
    try:
        tmp = settings_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=1)
        os.replace(tmp, settings_path())
    except Exception:
        pass


def default_download_dir():
    if IS_WIN:
        try:
            import ctypes
            from ctypes import wintypes
            # FOLDERID_Downloads
            guid = ctypes.c_byte * 16
            fid = guid(*bytes.fromhex("90e24d373f126545916439c4925e467b"))
            p = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(fid), 0, None, ctypes.byref(p)) == 0:
                d = p.value
                ctypes.windll.ole32.CoTaskMemFree(p)
                return os.path.join(d, APP_NAME)
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Downloads", APP_NAME)


# ---------------------------------------------------------------- Hilfsprogramme

DEV = bool(os.environ.get("YTD_DEV"))  # Entwicklung: Programme aus dem PATH nehmen
FROZEN = getattr(sys, "frozen", False)


def child_env():
    """Umgebung für gestartete Programme (ohne die Bibliothekspfade des gepackten Programms)."""
    env = os.environ.copy()
    if FROZEN and not IS_WIN:
        orig = env.get("LD_LIBRARY_PATH_ORIG")
        if orig is not None:
            env["LD_LIBRARY_PATH"] = orig
        else:
            env.pop("LD_LIBRARY_PATH", None)
        for k in ("PYTHONHOME", "PYTHONPATH", "TCL_LIBRARY", "TK_LIBRARY"):
            env.pop(k, None)
    return env


_SSL = None


def ssl_context():
    global _SSL
    if _SSL is None:
        import ssl
        try:
            import certifi
            _SSL = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            _SSL = ssl.create_default_context()
    return _SSL


def http_get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=timeout, context=ssl_context())


if IS_WIN:
    TOOL_SOURCES = [
        # (Name, URL, Dateien im Archiv (None = die Datei selbst), Zielname)
        ("yt-dlp", "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe", None, "yt-dlp.exe"),
        ("ffmpeg", "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
                   "ffmpeg-master-latest-win64-gpl.zip", ["ffmpeg.exe", "ffprobe.exe"], None),
        ("deno", "https://github.com/denoland/deno/releases/latest/download/"
                 "deno-x86_64-pc-windows-msvc.zip", ["deno.exe"], None),
    ]
else:
    TOOL_SOURCES = [
        ("yt-dlp", "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp_linux", None, "yt-dlp"),
        ("ffmpeg", "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
                   "ffmpeg-master-latest-linux64-gpl.tar.xz", ["ffmpeg", "ffprobe"], None),
        ("deno", "https://github.com/denoland/deno/releases/latest/download/"
                 "deno-x86_64-unknown-linux-gnu.zip", ["deno"], None),
    ]

# Player (mpv): neueste Version über die GitHub-Schnittstelle suchen
MPV_SOURCES_WIN = [("zhongfly/mpv-winbuild", r"^mpv-x86_64-\d{8}-git-[0-9a-f]+\.7z$"),
                   ("shinchiro/mpv-winbuild-cmake", r"^mpv-x86_64-\d{8}-git-[0-9a-f]+\.7z$"),
                   ("zhongfly/mpv-winbuild", r"^mpv-x86_64-v3-\d{8}-git-[0-9a-f]+\.7z$")]
MPV_SOURCES_LINUX = [("pkgforge-dev/mpv-AppImage", r"x86_64.*\.AppImage$")]


def find_release_asset(repo, pattern):
    data = json.load(http_get("https://api.github.com/repos/%s/releases/latest" % repo, timeout=30))
    for a in data.get("assets") or []:
        if re.search(pattern, a.get("name", "")):
            return a["browser_download_url"], a["name"]
    raise RuntimeError("keine passende Datei in " + repo)


class Tools:
    """Pfade zu yt-dlp, ffmpeg, ffprobe, deno und dem Player mpv."""

    def __init__(self):
        self.dir = os.path.join(data_dir(), "tools")
        os.makedirs(self.dir, exist_ok=True)
        ext = ".exe" if IS_WIN else ""
        self.ytdlp = os.path.join(self.dir, "yt-dlp" + ext)
        self.ffmpeg = os.path.join(self.dir, "ffmpeg" + ext)
        self.ffprobe = os.path.join(self.dir, "ffprobe" + ext)
        self.deno = os.path.join(self.dir, "deno" + ext)
        self.mpv = os.path.join(self.dir, "mpv.exe") if IS_WIN else os.path.join(self.dir, "mpv-app", "AppRun")
        if not IS_WIN:
            sysmpv = shutil.which("mpv")
            if sysmpv and not os.path.isfile(self.mpv):
                self.mpv = sysmpv  # vorhandenes mpv vom System nutzen
        if DEV:
            for attr, name in (("ytdlp", "yt-dlp"), ("ffmpeg", "ffmpeg"), ("ffprobe", "ffprobe"),
                               ("deno", "deno"), ("mpv", "mpv")):
                p = shutil.which(name)
                if p:
                    setattr(self, attr, p)

    @property
    def ffmpeg_dir(self):
        return os.path.dirname(self.ffmpeg)

    def missing(self):
        out = []
        if not os.path.isfile(self.ytdlp):
            out.append("yt-dlp")
        if not (os.path.isfile(self.ffmpeg) and os.path.isfile(self.ffprobe)):
            out.append("ffmpeg")
        if not os.path.isfile(self.deno) and not DEV:
            out.append("deno")
        return out

    def has_player(self):
        return os.path.isfile(self.mpv)

    def install(self, names, progress=None):
        """Lädt die genannten Programme (neu) herunter. progress(name, prozent oder None)."""
        if DEV:
            return
        for name, url, members, target in TOOL_SOURCES:
            if name not in names:
                continue
            tmp = os.path.join(self.dir, name + ".download")
            _download(url, tmp, lambda p, n=name: progress and progress(n, p))
            if members is None:
                final = os.path.join(self.dir, target)
                _replace(tmp, final)
                _make_exec(final)
            else:
                _extract(tmp, members, self.dir)
                os.remove(tmp)
            if progress:
                progress(name, 100.0)

    def install_player(self, progress=None):
        """Player mpv laden. Fehler hier verhindern keine Downloads."""
        if DEV:
            return
        if not IS_WIN:
            sysmpv = shutil.which("mpv")
            if sysmpv:
                self.mpv = sysmpv
                return
        sources = MPV_SOURCES_WIN if IS_WIN else MPV_SOURCES_LINUX
        last = None
        for repo, pattern in sources:
            try:
                url, name = find_release_asset(repo, pattern)
                tmp = os.path.join(self.dir, "mpv.download")
                _download(url, tmp, lambda p: progress and progress("mpv", p))
                if IS_WIN:
                    # 7-Zip-Archiv mit dem offiziellen 7zr.exe entpacken
                    seven = os.path.join(self.dir, "7zr.exe")
                    if not os.path.isfile(seven):
                        _download("https://www.7-zip.org/a/7zr.exe", seven + ".download", None)
                        _replace(seven + ".download", seven)
                    work = os.path.join(self.dir, "mpv-tmp")
                    shutil.rmtree(work, ignore_errors=True)
                    r = run_hidden([seven, "x", "-y", "-o" + work, tmp, "mpv.exe", "-r"], timeout=600)
                    found = None
                    for root_, _d, files in os.walk(work):
                        if "mpv.exe" in files:
                            found = os.path.join(root_, "mpv.exe")
                            break
                    if not found:
                        raise RuntimeError("mpv.exe nicht entpackt: " + (r.stdout or "")[-300:])
                    _replace(found, os.path.join(self.dir, "mpv.exe"))
                    shutil.rmtree(work, ignore_errors=True)
                    os.remove(tmp)
                    self.mpv = os.path.join(self.dir, "mpv.exe")
                else:
                    _make_exec(tmp)
                    work = os.path.join(self.dir, "mpv-unpack")
                    shutil.rmtree(work, ignore_errors=True)
                    os.makedirs(work)
                    r = subprocess.run([tmp, "--appimage-extract"], cwd=work, capture_output=True,
                                       env=child_env(), timeout=600)
                    # neuere AppImages entpacken nach "AppDir" und legen "squashfs-root" als Verweis an
                    root = None
                    for cand in ("squashfs-root", "AppDir"):
                        c = os.path.realpath(os.path.join(work, cand))
                        if os.path.isfile(os.path.join(c, "AppRun")):
                            root = c
                            break
                    if r.returncode != 0 or root is None:
                        raise RuntimeError("mpv-AppImage konnte nicht entpackt werden")
                    dest = os.path.join(self.dir, "mpv-app")
                    shutil.rmtree(dest, ignore_errors=True)
                    os.replace(root, dest)
                    shutil.rmtree(work, ignore_errors=True)
                    os.remove(tmp)
                    self.mpv = os.path.join(dest, "AppRun")
                if progress:
                    progress("mpv", 100.0)
                return
            except Exception as e:  # nächste Quelle versuchen
                last = e
        raise RuntimeError("mpv: %s" % last)

    def versions(self):
        out = {}
        for name, cmd in (("yt-dlp", [self.ytdlp, "--version"]), ("ffmpeg", [self.ffmpeg, "-version"]),
                          ("deno", [self.deno, "--version"]), ("mpv", [self.mpv, "--version"])):
            try:
                r = run_hidden(cmd, timeout=120)
                out[name] = (r.stdout or r.stderr).strip().splitlines()[0]
            except Exception as e:
                out[name] = "FEHLT: %s" % e
        return out


def _make_exec(path):
    if not IS_WIN:
        os.chmod(path, 0o755)


def _extract(archive, members, dest):
    if archive.endswith(".download") and zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for m in members:
                info = next((i for i in z.infolist() if i.filename.replace("\\", "/").split("/")[-1] == m), None)
                if info is None:
                    raise RuntimeError(m + " nicht im Archiv")
                part = os.path.join(dest, m + ".new")
                with z.open(info) as src, open(part, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
                _replace(part, os.path.join(dest, m))
                _make_exec(os.path.join(dest, m))
        return
    import tarfile
    with tarfile.open(archive, "r:*") as t:
        found = {}
        for ti in t:
            base = ti.name.split("/")[-1]
            if base in members and ti.isfile() and "/bin/" in "/" + ti.name:
                found[base] = ti
        for m in members:
            if m not in found:
                raise RuntimeError(m + " nicht im Archiv")
            part = os.path.join(dest, m + ".new")
            with t.extractfile(found[m]) as src, open(part, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            _replace(part, os.path.join(dest, m))
            _make_exec(os.path.join(dest, m))


def _replace(src, dst):
    for _ in range(10):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(0.5)  # Datei gerade in Benutzung (Virenscanner)
    os.replace(src, dst)


def _download(url, path, progress):
    with http_get(url, timeout=60) as r, open(path, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        last = 0
        while True:
            chunk = r.read(1 << 18)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            now = time.time()
            if progress and now - last > 0.2:
                last = now
                progress(got * 100.0 / total if total else None)
    if total and got < total:
        raise RuntimeError("Download unvollständig")


# ---------------------------------------------------------------- kleine Helfer

def run_hidden(cmd, timeout=None):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW,
                          encoding="utf-8", errors="replace", env=child_env(), stdin=subprocess.DEVNULL)


def safe_name(name, maxlen=150):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name or "")
    name = re.sub(r"\s+", " ", name).strip().strip(".")
    if not name:
        name = "Download"
    if name.upper() in ("CON", "PRN", "AUX", "NUL") or re.match(r"^(COM|LPT)\d$", name.upper()):
        name = "_" + name
    return name[:maxlen].rstrip(" .")


def fmt_time(sec):
    sec = int(round(sec or 0))
    h, rest = divmod(sec, 3600)
    m, s = divmod(rest, 60)
    return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)


def parse_time(text):
    """'1:05' / '1:02:03' / '65' -> Sekunden, None = ungültig"""
    if text is None:
        return None
    t = text.strip().replace(".", ":").replace(",", ":")
    if not t:
        return None
    total = 0
    try:
        for part in t.split(":"):
            total = total * 60 + int(part.strip())
    except ValueError:
        return None
    return total


def is_youtube(url):
    return bool(re.search(r"(youtube\.com|youtu\.be|youtube-nocookie\.com)", url or "", re.I))


def has_playlist(url):
    return bool(re.search(r"[?&]list=", url or ""))


def is_playlist_only(url):
    return bool(re.search(r"youtube\.com/playlist\?", url or "", re.I))


# ---------------------------------------------------------------- Infos laden

class InfoError(Exception):
    pass


# nur für den Selbsttest (z. B. --enable-file-urls)
GLOBAL_EXTRA = []


def _ytdlp_base(tools):
    args = [tools.ytdlp, "--encoding", "utf-8", "--no-colors", "--ignore-config"] + GLOBAL_EXTRA
    if os.path.isfile(tools.deno):
        args += ["--js-runtimes", "deno:" + tools.deno]
    if os.path.isdir(tools.ffmpeg_dir):
        args += ["--ffmpeg-location", tools.ffmpeg_dir]
    return args


def get_info(tools, url, playlist):
    cmd = _ytdlp_base(tools) + ["-J", "--no-warnings"]
    cmd += ["--flat-playlist", "--yes-playlist"] if playlist else ["--no-playlist"]
    cmd.append(url)
    r = run_hidden(cmd, timeout=180)
    if r.returncode != 0 or not r.stdout.strip():
        err = [l for l in (r.stderr or "").splitlines() if l.startswith("ERROR")]
        raise InfoError((err[-1] if err else (r.stderr or "").strip()[-400:]) or "unbekannter Fehler")
    data = json.loads(r.stdout)
    if data.get("_type") == "playlist" or "entries" in data:
        entries = []
        for e in data.get("entries") or []:
            if not e:
                continue
            u = e.get("url") or e.get("webpage_url")
            if u and not u.startswith("http") and e.get("id"):
                u = "https://www.youtube.com/watch?v=" + e["id"]
            if not u and e.get("id"):
                u = "https://www.youtube.com/watch?v=" + e["id"]
            if not u:
                continue
            if (e.get("title") or "") in ("[Private video]", "[Deleted video]"):
                continue
            entries.append({"url": u, "title": e.get("title") or u, "duration": e.get("duration"),
                            "uploader": e.get("uploader") or e.get("channel")})
        return {"type": "playlist", "title": data.get("title") or "Playlist",
                "uploader": data.get("uploader") or data.get("channel"),
                "thumbnail": _best_thumb(data), "entries": entries}
    return video_from_json(data)


def _best_thumb(d):
    if d.get("thumbnail"):
        return d["thumbnail"]
    th = d.get("thumbnails") or []
    th = [t for t in th if t.get("url")]
    if not th:
        return None
    th.sort(key=lambda t: (t.get("width") or 0) * (t.get("height") or 0))
    return th[-1]["url"]


def video_from_json(d):
    dur = d.get("duration") or 0
    audio_sizes = [f.get("filesize") or f.get("filesize_approx") or 0 for f in d.get("formats") or []
                   if f.get("vcodec") in (None, "none") and f.get("acodec") not in (None, "none")]
    audio_size = max(audio_sizes) if audio_sizes else (128000 / 8 * dur)
    heights = {}
    for f in d.get("formats") or []:
        h = f.get("height")
        if not h or f.get("vcodec") in (None, "none"):
            continue
        size = f.get("filesize") or f.get("filesize_approx") or ((f.get("tbr") or 0) * 1000 / 8 * dur)
        heights[h] = max(heights.get(h, 0), size)
    res = [(h, int((heights[h] + audio_size) / (1024 * 1024)) if heights[h] else None)
           for h in sorted(heights, reverse=True)]
    # Tonspuren (mehrsprachige Videos)
    tracks = {}
    for f in d.get("formats") or []:
        lang = f.get("language")
        if not lang or f.get("acodec") in (None, "none"):
            continue
        note = (f.get("format_note") or "").split(",")[0].strip()
        pref = f.get("language_preference") or 0
        is_orig = "original" in note.lower() or pref >= 10
        name = re.sub(r"\s*\boriginal\b", "", note, flags=re.I).strip() or lang
        t = tracks.setdefault(lang, {"lang": lang, "name": name, "original": False})
        t["original"] = t["original"] or is_orig
        if len(name) > len(t["name"]):
            t["name"] = name
    audio_tracks = sorted(tracks.values(), key=lambda t: (not t["original"], t["name"].lower()))
    if len(audio_tracks) < 2:
        audio_tracks = []
    chapters = []
    for c in d.get("chapters") or []:
        chapters.append({"start": float(c.get("start_time") or 0),
                         "end": float(c["end_time"]) if c.get("end_time") is not None else None,
                         "title": c.get("title") or ""})
    return {
        "type": "video",
        "url": d.get("webpage_url") or d.get("original_url"),
        "id": d.get("id"),
        "title": d.get("title") or "Video",
        "uploader": d.get("uploader") or d.get("channel") or "",
        "duration": dur,
        "thumbnail": _best_thumb(d),
        "is_live": d.get("is_live") or d.get("live_status") in ("is_live", "is_upcoming"),
        "resolutions": res,
        "chapters": chapters,
        "audio_tracks": audio_tracks,
    }


def search(tools, query, count=30):
    """YouTube-Suche: Liste von Videos (ohne Download)."""
    cmd = _ytdlp_base(tools) + ["-J", "--no-warnings", "--flat-playlist", "ytsearch%d:%s" % (count, query)]
    r = run_hidden(cmd, timeout=120)
    if r.returncode != 0 or not r.stdout.strip():
        err = [l for l in (r.stderr or "").splitlines() if l.startswith("ERROR")]
        raise InfoError((err[-1] if err else (r.stderr or "").strip()[-400:]) or "unbekannter Fehler")
    out = []
    for e in json.loads(r.stdout).get("entries") or []:
        if not e or not e.get("id"):
            continue
        if e.get("ie_key") not in (None, "Youtube") or len(e["id"]) != 11:
            continue  # Kanäle / Playlists in den Ergebnissen überspringen
        out.append({
            "id": e["id"],
            "url": "https://www.youtube.com/watch?v=" + e["id"],
            "title": e.get("title") or e["id"],
            "channel": e.get("channel") or e.get("uploader") or "",
            "duration": e.get("duration"),
            "thumb": "https://i.ytimg.com/vi/%s/mqdefault.jpg" % e["id"],
        })
    return out


# ---------------------------------------------------------------- Downloads

class Cancelled(Exception):
    pass


class DownloadError(Exception):
    pass


class Job:
    _next = 1

    def __init__(self, url, title, kind, outdir, height=0, start=None, end=None, section_fmt="mp3",
                 album=None, track=None, chapters=None, uploader="", audio_lang=None):
        self.id = Job._next
        Job._next += 1
        self.url = url
        self.title = title
        self.kind = kind          # mp3 | mp4 | chapters | section
        self.outdir = outdir
        self.height = height      # 0 = beste
        self.start = start
        self.end = end
        self.section_fmt = section_fmt
        self.album = album        # Playlist-Name -> Album-Tag
        self.track = track        # Titelnummer
        self.chapters = chapters or []
        self.uploader = uploader
        self.audio_lang = audio_lang  # gewählte Tonspur (Sprache), None = Standard
        self.state = "waiting"    # waiting | running | done | failed | cancelled
        self.percent = 0.0
        self.status = "waiting"
        self.error = ""
        self.files = []
        self.proc = None
        self.cancel_flag = threading.Event()


# Cover quadratisch zuschneiden (wie in der App)
CROP_COVER = ("ThumbnailsConvertor+FFmpeg_o:-c:v mjpeg -vf "
              "crop=\"'if(gt(ih,iw),iw,ih)':'if(gt(iw,ih),ih,iw)'\"")

PROGRESS_TMPL = "download:[P]%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s"


def _audio_args(lang=None):
    fmt = "ba[language=%s]/bestaudio/best" % lang if lang else "bestaudio/best"
    return ["-f", fmt, "-x", "--audio-format", "mp3", "--audio-quality", "192K",
            "--embed-metadata", "--embed-thumbnail", "--convert-thumbnails", "jpg", "--ppa", CROP_COVER]


def _video_args(height, lang=None):
    sort = "res:%d,vcodec:h264,acodec:m4a" % height if height else "res,vcodec:h264,acodec:m4a"
    fmt = "bv*+ba[language=%s]/bv*+ba/b" % lang if lang else "bv*+ba/b"
    return ["-f", fmt, "-S", sort, "--merge-output-format", "mp4", "--embed-metadata"]


def _name_prefix(job):
    return "%02d - " % job.track if job.track else ""


def run_job(job, tools, on_update, extra_args=None):
    """Führt einen Download aus. on_update(job) bei jeder Änderung. Wirft DownloadError/Cancelled."""
    os.makedirs(job.outdir, exist_ok=True)
    extra_args = extra_args or []
    if job.kind == "chapters":
        _run_chapters(job, tools, on_update, extra_args)
        return
    args = []
    phases = 1
    tmpl = _name_prefix(job) + "%(title)s.%(ext)s"
    lang = job.audio_lang
    if job.kind == "mp3":
        args = _audio_args(lang)
    elif job.kind == "mp4":
        args = _video_args(job.height, lang)
        phases = 2
    elif job.kind == "section":
        args = (_audio_args(lang) if job.section_fmt == "mp3"
                else _video_args(job.height, lang) + ["--force-keyframes-at-cuts"])
        phases = 1 if job.section_fmt == "mp3" else 2
        args += ["--download-sections", "*%s-%s" % (job.start, job.end)]
        tmpl = "%(title)s (" + fmt_time(job.start).replace(":", ".") + "-" + fmt_time(job.end).replace(":", ".") + ").%(ext)s"
    files = _ytdlp_download(job, tools, args + extra_args, tmpl, job.outdir, phases, on_update)
    if job.album or job.track:
        job.status = "converting"
        on_update(job)
        for f in files:
            tag_file(tools, f, album=job.album, track=job.track)
    job.files = files


def _ytdlp_download(job, tools, args, tmpl, outdir, phases, on_update):
    cmd = _ytdlp_base(tools) + [
        "--newline", "--progress", "--no-playlist", "--windows-filenames", "--no-mtime",
        "--progress-template", PROGRESS_TMPL,
        "--print", "after_move:[F]%(filepath)s",
        "-P", outdir, "-o", tmpl,
    ] + args + ["--", job.url]
    job.status = "downloading"
    job.percent = 0.0
    on_update(job)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                            encoding="utf-8", errors="replace", bufsize=1, env=child_env(),
                            stdin=subprocess.DEVNULL)
    job.proc = proc
    files, errors, tail = [], [], []
    phase, last_p = 0, 0.0
    try:
        for line in proc.stdout:
            if job.cancel_flag.is_set():
                break
            line = line.rstrip("\r\n")
            if line.startswith("[P]"):
                m = re.match(r"\[P\]\s*([\d.]+)%", line)
                if m:
                    p = float(m.group(1))
                    if p + 30 < last_p and phase + 1 < phases:
                        phase += 1  # zweiter Teil (Ton nach Bild)
                    last_p = p
                    total = (phase * 100.0 + p) / phases
                    job.percent = min(99.0, total)
                    job.status = "downloading" if total < 99.9 else "converting"
                    on_update(job)
            elif line.startswith("[F]"):
                files.append(line[3:].strip())
            else:
                if line.startswith("ERROR"):
                    errors.append(line)
                if line.strip():
                    tail.append(line)
                    tail = tail[-15:]
        proc.wait()
    finally:
        job.proc = None
    if job.cancel_flag.is_set():
        raise Cancelled()
    if proc.returncode != 0 or not files:
        msg = errors[-1] if errors else ("\n".join(tail[-5:]) or "yt-dlp: Fehler %s" % proc.returncode)
        raise DownloadError(msg)
    job.percent = 100.0
    return files


def kill(job):
    job.cancel_flag.set()
    p = job.proc
    if p is None:
        return
    try:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True,
                           creationflags=NO_WINDOW, timeout=20)
        else:
            p.kill()
    except Exception:
        pass


def tag_file(tools, path, album=None, track=None):
    """Album und Titelnummer nachträglich setzen (ohne neu umzuwandeln)."""
    if not (album or track) or not os.path.isfile(path):
        return
    root, ext = os.path.splitext(path)
    tmp = root + ".tag" + ext
    cmd = [tools.ffmpeg, "-y", "-v", "error", "-i", path, "-map", "0", "-c", "copy"]
    if ext.lower() == ".mp3":
        cmd += ["-id3v2_version", "3"]
    if album:
        cmd += ["-metadata", "album=" + album]
    if track:
        cmd += ["-metadata", "track=%d" % track]
    cmd.append(tmp)
    r = run_hidden(cmd, timeout=600)
    if r.returncode == 0 and os.path.isfile(tmp):
        _replace(tmp, path)
    elif os.path.exists(tmp):
        os.remove(tmp)


def _run_chapters(job, tools, on_update, extra_args):
    tmpdir = tempfile.mkdtemp(prefix=".ytd-", dir=job.outdir)
    try:
        files = _ytdlp_download(job, tools, _audio_args(job.audio_lang) + extra_args, "full.%(ext)s", tmpdir, 1,
                                on_update)
        if job.cancel_flag.is_set():
            raise Cancelled()
        job.status = "splitting"
        on_update(job)
        folder = os.path.join(job.outdir, safe_name(job.title))
        job.files = split_chapters(tools, files[0], job.chapters, job.title, job.uploader, folder, job)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def split_chapters(tools, full_mp3, chapters, album, artist, folder, job=None):
    """Eine MP3 in Kapitel zerlegen, jedes Kapitel mit Cover, Titel, Album und Nummer."""
    os.makedirs(folder, exist_ok=True)
    cover = os.path.join(os.path.dirname(full_mp3), "cover.jpg")
    r = run_hidden([tools.ffmpeg, "-y", "-v", "error", "-i", full_mp3, "-an", "-map", "0:v:0?", "-c:v", "copy",
                    "-frames:v", "1", cover], timeout=120)
    has_cover = r.returncode == 0 and os.path.isfile(cover) and os.path.getsize(cover) > 0
    out = []
    n = len(chapters)
    for i, ch in enumerate(chapters, 1):
        if job is not None and job.cancel_flag.is_set():
            raise Cancelled()
        title = ch.get("title") or "Kapitel %d" % i
        target = os.path.join(folder, "%02d - %s.mp3" % (i, safe_name(title, 120)))
        cmd = [tools.ffmpeg, "-y", "-v", "error", "-ss", "%.3f" % ch["start"]]
        if ch.get("end"):
            cmd += ["-to", "%.3f" % ch["end"]]
        cmd += ["-i", full_mp3]
        if has_cover:
            cmd += ["-i", cover, "-map", "0:a", "-map", "1:v", "-c:v", "copy", "-disposition:v", "attached_pic",
                    "-metadata:s:v", "title=Album cover", "-metadata:s:v", "comment=Cover (front)"]
        else:
            cmd += ["-map", "0:a"]
        cmd += ["-c:a", "copy", "-map_metadata", "-1", "-id3v2_version", "3",
                "-metadata", "title=" + title, "-metadata", "artist=" + (artist or ""),
                "-metadata", "album=" + (album or ""), "-metadata", "track=%d/%d" % (i, n), target]
        r = run_hidden(cmd, timeout=600)
        if r.returncode != 0:
            raise DownloadError("ffmpeg: " + (r.stderr or "").strip()[-300:])
        out.append(target)
        if job is not None:
            job.percent = 100.0 * i / n
    return out


def open_folder(path):
    os.makedirs(path, exist_ok=True)
    if IS_WIN:
        os.startfile(path)  # noqa
    else:
        subprocess.Popen(["xdg-open", path], env=child_env(), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

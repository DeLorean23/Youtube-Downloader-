# -*- coding: utf-8 -*-
"""
Youtube Downloader – Windows-Programm mit denselben Download-Funktionen wie DeLorean Tube:
MP3 mit Cover, MP4 mit Auflösung, Kapitel als einzelne MP3s, Abschnitt von–bis, ganze Playlists.
Sprache: Deutsch / English / Italiano.
Created by DeLorean23
"""
import io
import os
import queue
import sys
import threading
import traceback
import urllib.request

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    from PIL import Image, ImageTk
except Exception:  # pragma: no cover
    Image = ImageTk = None

import core
from i18n import LANGS, tr

VERSION = "1.1"

from theme import BG, CARD, CARD2, TEXT, DIM, ACCENT, ACCENT_DARK, GREEN, resource


class App:
    def __init__(self, root, selftest_dir=None):
        self.root = root
        self.settings = core.load_settings()
        self.lang = self.settings.get("lang") or "de"
        self.outdir = self.settings.get("outdir") or core.default_download_dir()
        self.tools = core.Tools()
        self.ready = False
        self.setup_complete = False
        self.player_ready = False
        self.setup_failed = None
        self.load_error = None
        self.info = None          # aktuell geladenes Video / Playlist
        self.thumb_img = None
        self.jobs = []
        self.job_rows = {}
        self.work_q = queue.Queue()
        self.events = queue.Queue()
        self.current = None
        self.texts = []           # (widget, key, attr) – für Sprachwechsel
        self.search_win = None
        self.pl_checked = None    # ausgewählte Playlist-Einträge (Index)
        self.player_error = None
        self.selftest_dir = selftest_dir

        root.title(tr("app_title", self.lang))
        root.configure(bg=BG)
        h = min(830, max(640, root.winfo_screenheight() - 90))
        root.geometry("1060x%d" % h)
        root.minsize(860, 640)
        try:
            if core.IS_WIN:
                root.iconbitmap(resource("icon.ico"))
            else:
                self._icon = ImageTk.PhotoImage(Image.open(resource("logo.png")))
                root.iconphoto(True, self._icon)
        except Exception:
            pass
        self._style()
        self._build()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        threading.Thread(target=self._worker, daemon=True).start()
        root.after(150, self._poll)
        self.setup_tools(force=False)

    # ------------------------------------------------------------ Aussehen

    def _style(self):
        s = ttk.Style(self.root)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        base_font = ("Segoe UI", 10) if core.IS_WIN else ("DejaVu Sans", 10)
        self.font = base_font
        self.font_b = (base_font[0], 10, "bold")
        self.font_title = (base_font[0], 15, "bold")
        self.font_big = (base_font[0], 12, "bold")
        s.configure(".", background=BG, foreground=TEXT, fieldbackground=CARD2, font=base_font,
                    bordercolor=CARD2, lightcolor=CARD2, darkcolor=CARD2, troughcolor=CARD2,
                    selectbackground=ACCENT, selectforeground="white", insertcolor=TEXT)
        s.configure("TFrame", background=BG)
        s.configure("Card.TFrame", background=CARD)
        s.configure("TLabel", background=BG, foreground=TEXT)
        s.configure("Card.TLabel", background=CARD, foreground=TEXT)
        s.configure("Dim.TLabel", background=BG, foreground=DIM)
        s.configure("CardDim.TLabel", background=CARD, foreground=DIM)
        s.configure("Title.TLabel", background=BG, foreground=TEXT, font=self.font_title)
        s.configure("Big.TLabel", background=CARD, foreground=TEXT, font=self.font_big)
        s.configure("TButton", background=CARD2, foreground=TEXT, padding=(12, 6), borderwidth=0,
                    focusthickness=2, focuscolor=ACCENT)
        s.map("TButton", background=[("disabled", "#1a1a1a"), ("pressed", "#3a3a3a"), ("active", "#333333")],
              foreground=[("disabled", "#666666")])
        s.configure("Accent.TButton", background=ACCENT, foreground="white", font=self.font_b, padding=(16, 8))
        s.map("Accent.TButton", background=[("disabled", "#4a2422"), ("pressed", ACCENT_DARK), ("active", "#ff5a50")],
              foreground=[("disabled", "#999999")])
        s.configure("TEntry", fieldbackground=CARD2, foreground=TEXT, padding=6, insertcolor=TEXT)
        s.configure("TCombobox", fieldbackground=CARD2, background=CARD2, foreground=TEXT, arrowcolor=TEXT,
                    padding=4)
        s.map("TCombobox", fieldbackground=[("readonly", CARD2), ("disabled", "#1a1a1a")],
              foreground=[("disabled", "#666666")], selectbackground=[("readonly", CARD2)],
              selectforeground=[("readonly", TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", CARD2)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        s.configure("Card.TRadiobutton", background=CARD, foreground=TEXT, indicatorbackground="#3a3a3a",
                    indicatorforeground=ACCENT, indicatorcolor="#3a3a3a", indicatormargin=(1, 1, 6, 1),
                    focuscolor=CARD, padding=3)
        s.map("Card.TRadiobutton",
              indicatorbackground=[("disabled", "#2a2a2a"), ("pressed", "#555555"), ("selected", ACCENT)],
              indicatorcolor=[("disabled", "#2a2a2a"), ("selected", ACCENT)],
              indicatorforeground=[("selected", "white")],
              background=[("active", CARD)], foreground=[("disabled", "#666666")])
        s.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=CARD2, bordercolor=CARD2,
                    lightcolor=ACCENT, darkcolor=ACCENT, thickness=10)
        s.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT, rowheight=26,
                    borderwidth=0)
        s.map("Treeview", background=[("selected", "#3a3a3a")], foreground=[("selected", TEXT)])
        s.configure("Check.Treeview", background=BG, fieldbackground=BG, foreground=TEXT, rowheight=26,
                    borderwidth=0)
        s.map("Check.Treeview", background=[("selected", BG)], foreground=[("selected", TEXT)])
        s.configure("Treeview.Heading", background=CARD2, foreground=DIM, borderwidth=0, padding=6)
        s.map("Treeview.Heading", background=[("active", CARD2)])
        s.configure("Vertical.TScrollbar", background=CARD2, troughcolor=CARD, arrowcolor=DIM, borderwidth=0,
                    lightcolor=CARD2, darkcolor=CARD2, bordercolor=CARD, gripcount=0)
        s.map("Vertical.TScrollbar", background=[("active", "#3a3a3a")])

    def T(self, key, **kw):
        return tr(key, self.lang, **kw)

    def _t(self, widget, key, attr="text"):
        """Text setzen und für den Sprachwechsel merken."""
        widget.configure(**{attr: self.T(key)})
        self.texts.append((widget, key, attr))
        return widget

    # ------------------------------------------------------------ Aufbau

    def _build(self):
        r = self.root
        outer = ttk.Frame(r, padding=(16, 12, 16, 8))
        outer.pack(fill="both", expand=True)

        # Kopfzeile
        top = ttk.Frame(outer)
        top.pack(fill="x")
        try:
            im = Image.open(resource("logo.png")).resize((34, 34))
            self.logo_img = ImageTk.PhotoImage(im)
            tk.Label(top, image=self.logo_img, bg=BG, bd=0).pack(side="left", padx=(0, 10))
        except Exception:
            pass
        self.lbl_title = ttk.Label(top, text="Youtube Downloader", style="Title.TLabel")
        self.lbl_title.pack(side="left")
        self.btn_update = self._t(ttk.Button(top, command=self.on_update), "update")
        self.btn_update.pack(side="right")
        self.btn_search = self._t(ttk.Button(top, style="Accent.TButton", command=self.open_search), "search_btn")
        self.btn_search.pack(side="right", padx=(0, 10))
        self.lang_box = ttk.Combobox(top, state="readonly", width=12, values=[n for _, n in LANGS])
        self.lang_box.current([c for c, _ in LANGS].index(self.lang) if self.lang in [c for c, _ in LANGS] else 0)
        self.lang_box.bind("<<ComboboxSelected>>", self.on_lang)
        self.lang_box.pack(side="right", padx=(0, 10))
        self.lbl_lang = self._t(ttk.Label(top, style="Dim.TLabel"), "language")
        self.lbl_lang.pack(side="right", padx=(0, 6))

        # Link
        urlrow = ttk.Frame(outer)
        urlrow.pack(fill="x", pady=(14, 4))
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(urlrow, textvariable=self.url_var, font=(self.font[0], 11))
        self.url_entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.url_entry.bind("<Return>", lambda e: self.on_load())
        self.add_context_menu(self.url_entry)
        self.btn_paste = self._t(ttk.Button(urlrow, command=self.on_paste), "paste")
        self.btn_paste.pack(side="left", padx=(8, 0))
        self.btn_load = self._t(ttk.Button(urlrow, style="Accent.TButton", command=self.on_load), "load")
        self.btn_load.pack(side="left", padx=(8, 0))
        self.lbl_hint = self._t(ttk.Label(outer, style="Dim.TLabel"), "url_hint")
        self.lbl_hint.pack(anchor="w")

        # Video / Playlist
        self.card = ttk.Frame(outer, style="Card.TFrame", padding=14)
        self.card.pack(fill="x", pady=(10, 8))
        self.card_inner = None
        self._empty_card()

        # Speicherort
        frow = ttk.Frame(outer)
        frow.pack(fill="x", pady=(2, 8))
        self.lbl_folder = self._t(ttk.Label(frow, style="Dim.TLabel"), "folder")
        self.lbl_folder.pack(side="left")
        self.folder_var = tk.StringVar(value=self.outdir)
        ttk.Label(frow, textvariable=self.folder_var).pack(side="left", padx=(6, 0), fill="x", expand=True)
        self.btn_open = self._t(ttk.Button(frow, command=lambda: core.open_folder(self.outdir)), "open_folder")
        self.btn_open.pack(side="right")
        self.btn_choose = self._t(ttk.Button(frow, command=self.on_choose), "choose")
        self.btn_choose.pack(side="right", padx=(0, 8))

        # Warteschlange
        qhead = ttk.Frame(outer)
        qhead.pack(fill="x")
        self.lbl_queue = ttk.Label(qhead, style="Title.TLabel")
        self._t(self.lbl_queue, "queue")
        self.lbl_queue.configure(font=self.font_big)
        self.lbl_queue.pack(side="left")
        self.btn_clear = self._t(ttk.Button(qhead, command=self.on_clear_done), "clear_done")
        self.btn_clear.pack(side="right")
        self.btn_cancel_all = self._t(ttk.Button(qhead, command=self.on_cancel_all), "cancel_all")
        self.btn_cancel_all.pack(side="right", padx=(0, 8))
        self.btn_cancel = self._t(ttk.Button(qhead, command=self.on_cancel), "cancel")
        self.btn_cancel.pack(side="right", padx=(0, 8))

        tf = ttk.Frame(outer)
        tf.pack(fill="both", expand=True, pady=(8, 6))
        self.tree = ttk.Treeview(tf, columns=("title", "kind", "status"), show="headings", selectmode="extended",
                                 height=4)
        self.tree.column("title", width=430, anchor="w")
        self.tree.column("kind", width=240, anchor="w")
        self.tree.column("status", width=220, anchor="w")
        self.tree.tag_configure("done", foreground=GREEN)
        self.tree.tag_configure("failed", foreground=ACCENT)
        self.tree.tag_configure("cancelled", foreground=DIM)
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self.on_tree_double)

        prow = ttk.Frame(outer)
        prow.pack(fill="x")
        self.bar = ttk.Progressbar(prow, maximum=100)
        self.bar.pack(side="left", fill="x", expand=True)
        self.pct = ttk.Label(prow, text="", width=6, anchor="e")
        self.pct.pack(side="left", padx=(8, 0))
        self.total_lbl = ttk.Label(outer, text="", style="Dim.TLabel")
        self.total_lbl.pack(anchor="w", pady=(4, 0))

        # Fußzeile
        foot = ttk.Frame(outer)
        foot.pack(fill="x", pady=(6, 0))
        self.status_lbl = ttk.Label(foot, text="", style="Dim.TLabel")
        self.status_lbl.pack(side="left")
        ttk.Label(foot, text="v%s · Created by DeLorean23" % VERSION, style="Dim.TLabel").pack(side="right")
        self._headings()
        self.url_entry.focus_set()

    # ------------------------------------------------------------ Rechtsklick-Menü

    def add_context_menu(self, widget):
        widget.bind("<Button-3>", lambda e: self._context_menu(e, widget), add="+")
        if sys.platform == "darwin":
            widget.bind("<Button-2>", lambda e: self._context_menu(e, widget), add="+")

    def _context_menu(self, event, w):
        w.focus_set()
        m = self.build_context_menu(w)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def build_context_menu(self, w):
        m = tk.Menu(self.root, tearoff=0, bg=CARD2, fg=TEXT, activebackground=ACCENT, activeforeground="white",
                    bd=0, relief="flat")

        def has_sel():
            try:
                return bool(w.selection_present())
            except tk.TclError:
                return False

        def paste():
            try:
                text = self.root.clipboard_get()
            except tk.TclError:
                return
            if has_sel():
                w.delete("sel.first", "sel.last")
            w.insert("insert", text.strip())

        def select_all():
            w.select_range(0, "end")
            w.icursor("end")

        m.add_command(label=self.T("cut"), command=lambda: w.event_generate("<<Cut>>"),
                      state="normal" if has_sel() else "disabled")
        m.add_command(label=self.T("copy"), command=lambda: w.event_generate("<<Copy>>"),
                      state="normal" if has_sel() else "disabled")
        m.add_command(label=self.T("paste"), command=paste)
        m.add_separator()
        m.add_command(label=self.T("select_all_text"), command=select_all)
        self.ctx_menu = m
        return m

    def open_search(self):
        if self.search_win is not None and self.search_win.alive():
            self.search_win.win.deiconify()
            self.search_win.win.lift()
            self.search_win.entry.focus_set()
            return self.search_win
        import search
        self.search_win = search.SearchWindow(self)
        return self.search_win

    def _headings(self):
        self.tree.heading("title", text=self.T("col_title"))
        self.tree.heading("kind", text=self.T("col_kind"))
        self.tree.heading("status", text=self.T("col_status"))

    def _clear_card(self):
        if self.card_inner is not None:
            self.card_inner.destroy()
        self.card_inner = ttk.Frame(self.card, style="Card.TFrame")
        self.card_inner.pack(fill="both", expand=True)
        return self.card_inner

    def _empty_card(self, text=None):
        f = self._clear_card()
        lbl = ttk.Label(f, text=text or self.T("url_hint"), style="CardDim.TLabel", anchor="center",
                        justify="center")
        lbl.pack(fill="both", expand=True, pady=60)
        return lbl

    # ------------------------------------------------------------ Sprache

    def on_lang(self, _e=None):
        self.lang = LANGS[self.lang_box.current()][0]
        self.settings["lang"] = self.lang
        core.save_settings(self.settings)
        for w, key, attr in self.texts:
            try:
                w.configure(**{attr: self.T(key)})
            except tk.TclError:
                pass
        self.root.title(self.T("app_title"))
        self._headings()
        for j in self.jobs:
            self._update_row(j)
        self._update_total()
        if self.info is not None:
            self.show_info(self.info, keep=True)
        else:
            self._empty_card()
        if self.ready:
            self.status_lbl.configure(text=self.T("setup_done"))
        if self.search_win is not None and self.search_win.alive():
            self.search_win.refresh_texts()

    # ------------------------------------------------------------ Einrichtung / Update

    def setup_tools(self, force):
        names = ["yt-dlp", "ffmpeg", "deno"] if force else self.tools.missing()
        need_player = force or not self.tools.has_player()
        if not names and not need_player:
            self._set_ready(True)
            self.player_ready = True
            self.setup_complete = True
            return
        self.setup_complete = False
        self._set_ready(not names)
        self.setup_failed = None

        def run():
            try:
                if names:
                    self.tools.install(names, progress=lambda n, p: self.events.put(("setup", n, p)))
                    self.events.put(("setup_core_ok", None))
            except Exception as e:
                self.events.put(("setup_fail", str(e)))
                return
            if need_player:
                try:
                    self.tools.install_player(progress=lambda n, p: self.events.put(("setup", n, p)))
                    self.player_error = None
                except Exception as e:
                    self.player_error = str(e)
            self.events.put(("setup_ok", force))

        threading.Thread(target=run, daemon=True).start()

    def _set_ready(self, ok):
        self.ready = ok
        state = "!disabled" if ok else "disabled"
        for b in (self.btn_load, self.btn_update):
            b.state([state])
        if ok:
            self.status_lbl.configure(text=self.T("setup_done"))

    def on_update(self):
        if any(j.state in ("waiting", "running") for j in self.jobs):
            messagebox.showinfo(self.T("app_title"), self.T("busy"))
            return
        self.setup_tools(force=True)

    # ------------------------------------------------------------ Link laden

    def on_paste(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            return
        self.url_var.set(text.strip())
        self.on_load()

    def on_load(self):
        url = self.url_var.get().strip()
        if not self.ready:
            return
        if not url or not (core.is_youtube(url) or (self.selftest_dir and url.startswith("http://127.0.0.1"))):
            messagebox.showwarning(self.T("app_title"), self.T("bad_url"))
            return
        playlist = core.is_playlist_only(url)
        if not playlist and core.has_playlist(url):
            playlist = messagebox.askyesno(self.T("video_or_list_title"), self.T("video_or_list"))
        self.btn_load.state(["disabled"])
        self.info = None
        self._empty_card(self.T("loading"))

        def run():
            try:
                info = core.get_info(self.tools, url, playlist)
                self.events.put(("info", info))
            except Exception as e:
                self.events.put(("info_fail", str(e)))

        threading.Thread(target=run, daemon=True).start()

    def _load_thumb(self, url, label):
        if not url or Image is None:
            return

        def run():
            try:
                req = urllib.request.Request(url, headers={"User-Agent": core.UA})
                data = urllib.request.urlopen(req, timeout=20).read()
                im = Image.open(io.BytesIO(data)).convert("RGB")
                im.thumbnail((320, 180))
                self.events.put(("thumb", (im, label)))
            except Exception:
                pass

        threading.Thread(target=run, daemon=True).start()

    # ------------------------------------------------------------ Anzeige Video / Playlist

    def show_info(self, info, keep=False):
        prev = getattr(self, "opt", None) if keep else None
        self.info = info
        f = self._clear_card()
        holder = tk.Frame(f, bg=CARD2, width=320, height=180)
        holder.grid(row=0, column=0, rowspan=2, sticky="nw")
        holder.pack_propagate(False)
        left = tk.Label(holder, bg=CARD2, bd=0)
        left.pack(fill="both", expand=True)
        if self.thumb_img is not None and keep:
            left.configure(image=self.thumb_img)
        else:
            self.thumb_img = None
            self._load_thumb(info.get("thumbnail"), left)
        self.thumb_label = left
        right = ttk.Frame(f, style="Card.TFrame", padding=(16, 0, 0, 0))
        right.grid(row=0, column=1, sticky="nsew")
        f.columnconfigure(1, weight=1)
        ttk.Label(right, text=info["title"], style="Big.TLabel", wraplength=600, justify="left").pack(anchor="w")
        if info["type"] == "playlist":
            sub = self.T("playlist") + " · " + self.T("videos", n=len(info["entries"]))
            if info.get("uploader"):
                sub += " · " + info["uploader"]
            ttk.Label(right, text=sub, style="CardDim.TLabel").pack(anchor="w", pady=(2, 10))
            self._playlist_options(right, prev)
        else:
            sub = info.get("uploader") or ""
            if info.get("duration"):
                sub += (" · " if sub else "") + self.T("duration") + " " + core.fmt_time(info["duration"])
            ttk.Label(right, text=sub, style="CardDim.TLabel").pack(anchor="w", pady=(2, 10))
            self._video_options(right, prev)

    def _video_options(self, parent, prev):
        info = self.info
        o = self.opt = {
            "mode": tk.StringVar(value=prev["mode"].get() if prev else "mp3"),
            "res": tk.StringVar(),
            "from": tk.StringVar(value=prev["from"].get() if prev else "0:00"),
            "to": tk.StringVar(value=prev["to"].get() if prev else core.fmt_time(min(info.get("duration") or 30, 30))),
            "sfmt": tk.StringVar(value=prev["sfmt"].get() if prev else "mp3"),
        }
        res = info.get("resolutions") or []
        self.res_values = [h for h, _ in res]
        labels = []
        for h, mb in res:
            lbl = "%dp" % h
            if mb:
                lbl += "  (" + self.T("size_ca", mb=mb) + ")"
            labels.append(lbl)
        grid = ttk.Frame(parent, style="Card.TFrame")
        grid.pack(anchor="w", fill="x")
        rb = lambda text, val, row: ttk.Radiobutton(grid, text=text, value=val, variable=o["mode"],
                                                    style="Card.TRadiobutton", command=self._mode_changed
                                                    ).grid(row=row, column=0, sticky="w", pady=2)
        rb(self.T("mp3"), "mp3", 0)
        rb(self.T("mp4"), "mp4", 1)
        resrow = ttk.Frame(grid, style="Card.TFrame")
        resrow.grid(row=1, column=1, sticky="w", padx=(12, 0))
        ttk.Label(resrow, text=self.T("resolution"), style="CardDim.TLabel").pack(side="left")
        self.res_box = ttk.Combobox(resrow, state="readonly", width=24, values=labels, textvariable=o["res"])
        if labels:
            idx = 0
            if prev is not None and getattr(self, "_res_idx", None) is not None:
                idx = min(self._res_idx, len(labels) - 1)
            else:
                for i, h in enumerate(self.res_values):  # Vorgabe 1080p oder beste darunter
                    if h <= 1080:
                        idx = i
                        break
            self.res_box.current(idx)
        self.res_box.bind("<<ComboboxSelected>>", lambda e: setattr(self, "_res_idx", self.res_box.current()))
        self.res_box.pack(side="left", padx=(6, 0))
        # Tonspur (nur wenn das Video mehrere hat)
        self.audio_langs = [t["lang"] for t in info.get("audio_tracks") or []]
        self.audio_box = None
        if self.audio_langs:
            arow = ttk.Frame(grid, style="Card.TFrame")
            arow.grid(row=0, column=1, sticky="w", padx=(12, 0))
            ttk.Label(arow, text=self.T("audio_track"), style="CardDim.TLabel").pack(side="left")
            names = [t["name"] + (" (" + self.T("original") + ")" if t["original"] else "")
                     for t in info["audio_tracks"]]
            self.audio_box = ttk.Combobox(arow, state="readonly", width=30, values=names)
            self.audio_box.current(min(getattr(self, "_audio_idx", 0), len(names) - 1) if prev is not None else 0)
            self.audio_box.bind("<<ComboboxSelected>>", lambda e: setattr(self, "_audio_idx", self.audio_box.current()))
            self.audio_box.pack(side="left", padx=(6, 0))
        n = len(info.get("chapters") or [])
        chap = ttk.Radiobutton(grid, text=self.T("chapters", n=n) if n >= 2 else self.T("no_chapters"),
                               value="chapters", variable=o["mode"], style="Card.TRadiobutton",
                               command=self._mode_changed)
        chap.grid(row=2, column=0, columnspan=2, sticky="w", pady=2)
        if n < 2:
            chap.state(["disabled"])
            if o["mode"].get() == "chapters":
                o["mode"].set("mp3")
        rb(self.T("section"), "section", 3)
        sec = ttk.Frame(grid, style="Card.TFrame")
        sec.grid(row=4, column=0, columnspan=2, sticky="w", padx=(24, 0), pady=(2, 0))
        ttk.Label(sec, text=self.T("from"), style="CardDim.TLabel").pack(side="left")
        self.e_from = ttk.Entry(sec, textvariable=o["from"], width=9)
        self.e_from.pack(side="left", padx=(6, 12))
        ttk.Label(sec, text=self.T("to"), style="CardDim.TLabel").pack(side="left")
        self.e_to = ttk.Entry(sec, textvariable=o["to"], width=9)
        self.e_to.pack(side="left", padx=(6, 12))
        ttk.Label(sec, text=self.T("as"), style="CardDim.TLabel").pack(side="left")
        self.r_smp3 = ttk.Radiobutton(sec, text="MP3", value="mp3", variable=o["sfmt"], style="Card.TRadiobutton",
                                      command=self._mode_changed)
        self.r_smp3.pack(side="left", padx=(6, 0))
        self.r_smp4 = ttk.Radiobutton(sec, text="MP4", value="mp4", variable=o["sfmt"], style="Card.TRadiobutton",
                                      command=self._mode_changed)
        self.r_smp4.pack(side="left", padx=(6, 0))
        ttk.Label(sec, text="   " + self.T("time_hint"), style="CardDim.TLabel").pack(side="left")
        self.btn_dl = ttk.Button(parent, text=self.T("download"), style="Accent.TButton", command=self.on_download)
        self.btn_dl.pack(anchor="w", pady=(12, 0))
        if info.get("is_live"):
            self.btn_dl.state(["disabled"])
            ttk.Label(parent, text=self.T("live"), style="CardDim.TLabel").pack(anchor="w", pady=(4, 0))
        self._mode_changed()

    def _mode_changed(self):
        o = self.opt
        if "from" not in o:
            return
        m = o["mode"].get()
        sec = m == "section"
        for w in (self.e_from, self.e_to, self.r_smp3, self.r_smp4):
            w.state(["!disabled"] if sec else ["disabled"])
        need_res = m == "mp4" or (sec and o["sfmt"].get() == "mp4")
        self.res_box.state(["readonly", "!disabled"] if need_res and self.res_values else ["disabled"])

    def _check_images(self):
        if getattr(self, "_chk_on", None) is None and Image is not None:
            from PIL import ImageDraw
            def box(on):
                im = Image.new("RGBA", (72, 72), (0, 0, 0, 0))
                d = ImageDraw.Draw(im)
                if on:
                    d.rounded_rectangle((4, 4, 68, 68), radius=12, fill=(61, 220, 132, 255))
                    d.line([(18, 38), (31, 52), (55, 22)], fill=(15, 15, 15, 255), width=9, joint="curve")
                else:
                    d.rounded_rectangle((6, 6, 66, 66), radius=12, outline=(120, 120, 120, 255), width=5)
                return ImageTk.PhotoImage(im.resize((18, 18), Image.LANCZOS))
            self._chk_on, self._chk_off = box(True), box(False)
        return getattr(self, "_chk_on", None), getattr(self, "_chk_off", None)

    def _playlist_options(self, parent, prev):
        info = self.info
        entries = info["entries"]
        n = len(entries)
        if prev is None or self.pl_checked is None:
            self.pl_checked = set(range(n))   # am Anfang alle ausgewählt
        o = self.opt = {"mode": tk.StringVar(value=prev["mode"].get() if prev else "mp3"), "q": tk.StringVar()}
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(anchor="w", fill="x")
        ttk.Radiobutton(row, text=self.T("as_mp3"), value="mp3", variable=o["mode"], style="Card.TRadiobutton",
                        command=self._pl_mode).pack(side="left")
        ttk.Radiobutton(row, text=self.T("as_mp4"), value="mp4", variable=o["mode"], style="Card.TRadiobutton",
                        command=self._pl_mode).pack(side="left", padx=(14, 0))
        ttk.Label(row, text="   " + self.T("quality_all"), style="CardDim.TLabel").pack(side="left")
        self.pl_heights = [1080, 720, 480, 360]
        vals = [self.T("best_below", h=h) for h in self.pl_heights[:-1]] + ["360p"]
        self.q_box = ttk.Combobox(row, state="readonly", width=26, values=vals, textvariable=o["q"])
        self.q_box.current(getattr(self, "_q_idx", 0))
        self.q_box.bind("<<ComboboxSelected>>", lambda e: setattr(self, "_q_idx", self.q_box.current()))
        self.q_box.pack(side="left", padx=(6, 0))

        lf = ttk.Frame(parent, style="Card.TFrame")
        lf.pack(fill="both", expand=True, pady=(8, 0))
        self.pl_tree = ttk.Treeview(lf, columns=("nr", "title", "dur"), show="tree headings", height=6,
                                    selectmode="none", style="Check.Treeview")
        self.pl_tree.column("#0", width=40, stretch=False, anchor="center")
        self.pl_tree.column("nr", width=44, stretch=False, anchor="e")
        self.pl_tree.column("title", width=420, anchor="w")
        self.pl_tree.column("dur", width=70, stretch=False, anchor="e")
        self.pl_tree.heading("#0", text="✔")
        self.pl_tree.heading("nr", text="#")
        self.pl_tree.heading("title", text=self.T("col_title"))
        self.pl_tree.heading("dur", text=self.T("duration"))
        on, off = self._check_images()
        for i, e in enumerate(entries):
            self.pl_tree.insert("", "end", iid=str(i), image=on if i in self.pl_checked else off,
                                values=(i + 1, e["title"], core.fmt_time(e["duration"]) if e.get("duration") else ""),
                                tags=("on",) if i in self.pl_checked else ("off",))
        self.pl_tree.tag_configure("off", foreground="#777777")
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.pl_tree.yview)
        self.pl_tree.configure(yscrollcommand=sb.set)
        self.pl_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.pl_tree.bind("<Button-1>", self._pl_click)
        self.pl_tree.bind("<space>", lambda e: self._pl_toggle(self.pl_tree.focus()))

        brow = ttk.Frame(parent, style="Card.TFrame")
        brow.pack(anchor="w", fill="x", pady=(8, 0))
        self.btn_dl = ttk.Button(brow, text=self.T("download"), style="Accent.TButton", command=self.on_download)
        self.btn_dl.pack(side="left")
        ttk.Button(brow, text=self.T("check_all"), command=lambda: self._pl_set_all(True)).pack(side="left", padx=(12, 0))
        ttk.Button(brow, text=self.T("check_none"), command=lambda: self._pl_set_all(False)).pack(side="left",
                                                                                               padx=(8, 0))
        self.pl_count = ttk.Label(brow, text="", style="CardDim.TLabel")
        self.pl_count.pack(side="left", padx=(12, 0))
        self._pl_update_count()
        self._pl_mode()

    def _pl_click(self, e):
        iid = self.pl_tree.identify_row(e.y)
        if iid and self.pl_tree.identify_region(e.x, e.y) in ("tree", "cell"):
            self.pl_tree.focus(iid)
            self._pl_toggle(iid)
        return "break"

    def _pl_toggle(self, iid):
        if not iid:
            return
        i = int(iid)
        if i in self.pl_checked:
            self.pl_checked.discard(i)
        else:
            self.pl_checked.add(i)
        self._pl_paint(i)
        self._pl_update_count()

    def _pl_paint(self, i):
        on, off = self._check_images()
        sel = i in self.pl_checked
        self.pl_tree.item(str(i), image=on if sel else off, tags=("on",) if sel else ("off",))

    def _pl_set_all(self, value):
        n = len(self.info["entries"])
        self.pl_checked = set(range(n)) if value else set()
        for i in range(n):
            self._pl_paint(i)
        self._pl_update_count()

    def _pl_update_count(self):
        n, m = len(self.pl_checked), len(self.info["entries"])
        self.pl_count.configure(text=self.T("selected", n=n, m=m))
        self.btn_dl.state(["!disabled"] if n else ["disabled"])

    def _pl_mode(self):
        self.q_box.state(["readonly", "!disabled"] if self.opt["mode"].get() == "mp4" else ["disabled"])

    # ------------------------------------------------------------ Download starten

    def on_download(self):
        info = self.info
        if info is None:
            return
        new = []
        if info["type"] == "playlist":
            folder = os.path.join(self.outdir, core.safe_name(info["title"]))
            mp3 = self.opt["mode"].get() == "mp3"
            h = self.pl_heights[self.q_box.current()]
            if not self.pl_checked:
                messagebox.showwarning(self.T("app_title"), self.T("nothing_selected"))
                return
            for i, e in enumerate(info["entries"], 1):
                if (i - 1) not in self.pl_checked:
                    continue  # Haken entfernt -> nicht herunterladen
                new.append(core.Job(e["url"], e["title"], "mp3" if mp3 else "mp4", folder,
                                    height=0 if mp3 else h, album=info["title"], track=i,
                                    uploader=e.get("uploader") or ""))
        else:
            m = self.opt["mode"].get()
            url = info["url"]
            lang = None
            if self.audio_box is not None and self.audio_box.current() >= 0:
                lang = self.audio_langs[self.audio_box.current()]
            h = self.res_values[self.res_box.current()] if self.res_values and self.res_box.current() >= 0 else 0
            if m == "mp3":
                new.append(core.Job(url, info["title"], "mp3", self.outdir, uploader=info["uploader"], audio_lang=lang))
            elif m == "mp4":
                new.append(core.Job(url, info["title"], "mp4", self.outdir, height=h, uploader=info["uploader"],
                                    audio_lang=lang))
            elif m == "chapters":
                new.append(core.Job(url, info["title"], "chapters", self.outdir, chapters=info["chapters"],
                                    uploader=info["uploader"], audio_lang=lang))
            else:
                s = core.parse_time(self.opt["from"].get())
                e = core.parse_time(self.opt["to"].get())
                dur = info.get("duration") or 0
                if s is None or e is None or e <= s or (dur and s >= dur):
                    messagebox.showwarning(self.T("app_title"), self.T("bad_time"))
                    return
                if dur:
                    e = min(e, int(dur + 0.999))
                fmt = self.opt["sfmt"].get()
                new.append(core.Job(url, info["title"], "section", self.outdir, height=h if fmt == "mp4" else 0,
                                    start=s, end=e, section_fmt=fmt, uploader=info["uploader"], audio_lang=lang))
        for j in new:
            self.jobs.append(j)
            self.job_rows[j.id] = self.tree.insert("", "end", values=(j.title, self._kind_text(j), ""))
            self._update_row(j)
            self.work_q.put(j)
        self.status_lbl.configure(text=self.T("added", n=len(new)))
        self._update_total()

    def _kind_text(self, j):
        if j.kind == "mp3":
            return self.T("kind_mp3")
        if j.kind == "mp4":
            return self.T("kind_mp4", h=j.height) if j.height else "MP4"
        if j.kind == "chapters":
            return self.T("kind_chapters")
        k = j.section_fmt.upper()
        if j.section_fmt == "mp4" and j.height:
            k += " %dp" % j.height
        return self.T("kind_section", k=k) + " " + core.fmt_time(j.start) + "–" + core.fmt_time(j.end)

    def _status_text(self, j):
        if j.state == "running":
            if j.status == "downloading":
                return self.T("downloading", p="%d %%" % int(j.percent))
            if j.status == "splitting":
                return self.T("splitting")
            return self.T("converting")
        if j.state == "failed":
            return self.T("failed") + ": " + (j.error or "")[:120]
        return self.T(j.state)

    def _update_row(self, j):
        row = self.job_rows.get(j.id)
        if not row or not self.tree.exists(row):
            return
        tags = (j.state,) if j.state in ("done", "failed", "cancelled") else ()
        self.tree.item(row, values=(j.title, self._kind_text(j), self._status_text(j)), tags=tags)

    def _update_total(self):
        active = [j for j in self.jobs if j.state != "cancelled"]
        done = sum(1 for j in active if j.state == "done")
        self.total_lbl.configure(text=self.T("total", d=done, n=len(active)) if active else "")
        cur = self.current
        if cur is not None and cur.state == "running":
            self.bar["value"] = cur.percent
            self.pct.configure(text="%d %%" % int(cur.percent))
        elif active and all(j.state in ("done", "failed") for j in active):
            self.bar["value"] = 100
            self.pct.configure(text="100 %")

    # ------------------------------------------------------------ Arbeiter

    def _worker(self):
        while True:
            j = self.work_q.get()
            if j.state != "waiting":
                continue
            self.current = j
            j.state = "running"
            self.events.put(("job", j))
            try:
                core.run_job(j, self.tools, lambda job: self.events.put(("job", job)))
                j.state = "done"
                j.percent = 100.0
            except core.Cancelled:
                j.state = "cancelled"
            except Exception as e:
                if j.cancel_flag.is_set():
                    j.state = "cancelled"
                else:
                    j.state = "failed"
                    j.error = str(e).replace("ERROR: ", "").strip()
                    if self.selftest_dir:
                        j.error += "\n" + traceback.format_exc()
            self.events.put(("job", j))
            self.current = None

    def _poll(self):
        latest = {}
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "job":
                    latest[ev[1].id] = ev[1]
                elif kind == "setup":
                    _, name, p = ev
                    self.status_lbl.configure(text=self.T("setup", what=name, p="" if p is None else "%d %%" % p))
                elif kind == "setup_core_ok":
                    self._set_ready(True)
                elif kind == "setup_ok":
                    self.setup_complete = True
                    self._set_ready(True)
                    self.player_ready = self.tools.has_player()
                    if ev[1]:
                        v = self.tools.versions()
                        messagebox.showinfo(self.T("app_title"), self.T("update_done") + "\n\n" +
                                            "\n".join("%s: %s" % kv for kv in v.items()))
                elif kind == "setup_fail":
                    self.setup_failed = ev[1]
                    self.status_lbl.configure(text=self.T("failed"))
                    self.btn_update.state(["!disabled"])
                    if not self.selftest_dir:
                        messagebox.showerror(self.T("error_title"), self.T("setup_fail", e=ev[1]))
                elif kind == "info":
                    self.btn_load.state(["!disabled"])
                    self.thumb_img = None
                    self.pl_checked = None
                    self._audio_idx = 0
                    self.show_info(ev[1])
                elif kind == "info_fail":
                    self.load_error = ev[1]
                    self.btn_load.state(["!disabled"])
                    self.info = None
                    self._empty_card(self.T("load_fail", e=ev[1][:400]))
                elif kind == "thumb":
                    im, label = ev[1]
                    try:
                        self.thumb_img = ImageTk.PhotoImage(im)
                        label.configure(image=self.thumb_img)
                    except tk.TclError:
                        pass
        except queue.Empty:
            pass
        for j in latest.values():
            self._update_row(j)
        if latest:
            self._update_total()
        self.root.after(150, self._poll)

    # ------------------------------------------------------------ Knöpfe Warteschlange

    def _selected_jobs(self):
        ids = set(self.tree.selection())
        return [j for j in self.jobs if self.job_rows.get(j.id) in ids]

    def _cancel_job(self, j):
        if j.state == "waiting":
            j.state = "cancelled"
            j.cancel_flag.set()
            self._update_row(j)
        elif j.state == "running":
            core.kill(j)

    def on_cancel(self):
        sel = self._selected_jobs() or ([self.current] if self.current else [])
        for j in sel:
            self._cancel_job(j)
        self._update_total()

    def on_cancel_all(self):
        for j in self.jobs:
            self._cancel_job(j)
        self._update_total()

    def on_clear_done(self):
        keep = []
        for j in self.jobs:
            if j.state in ("done", "cancelled", "failed"):
                row = self.job_rows.pop(j.id, None)
                if row and self.tree.exists(row):
                    self.tree.delete(row)
            else:
                keep.append(j)
        self.jobs = keep
        self.bar["value"] = 0
        self.pct.configure(text="")
        self._update_total()

    def on_tree_double(self, _e):
        for j in self._selected_jobs():
            if j.state == "failed":
                messagebox.showerror(self.T("error_title"), j.title + "\n\n" + j.error)
            elif j.files:
                core.open_folder(os.path.dirname(j.files[0]))

    def on_choose(self):
        d = filedialog.askdirectory(initialdir=self.outdir if os.path.isdir(self.outdir) else None)
        if d:
            self.outdir = os.path.normpath(d)
            self.folder_var.set(self.outdir)
            self.settings["outdir"] = self.outdir
            core.save_settings(self.settings)

    def on_close(self):
        busy = [j for j in self.jobs if j.state in ("waiting", "running")]
        if busy and not self.selftest_dir:
            if not messagebox.askyesno(self.T("app_title"), self.T("quit_busy")):
                return
        for j in busy:
            self._cancel_job(j)
        self.root.destroy()


def main():
    # Fenster-Programm ohne Konsole: Fehlermeldungen in eine Datei schreiben
    if sys.stderr is None or sys.stdout is None:
        try:
            log = open(os.path.join(core.data_dir(), "fehler.log"), "a", encoding="utf-8", buffering=1)
            sys.stderr = sys.stderr or log
            sys.stdout = sys.stdout or log
        except Exception:
            pass
    selftest = None
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        selftest = os.path.abspath(sys.argv[i + 1] if i + 1 < len(sys.argv) else "selftest-out")
    if core.IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DeLorean23.YoutubeDownloader")
        except Exception:
            pass
    root = tk.Tk()
    app = App(root, selftest_dir=selftest)
    if selftest:
        import selftest as st
        st.start(app, selftest)
    root.mainloop()


if __name__ == "__main__":
    main()

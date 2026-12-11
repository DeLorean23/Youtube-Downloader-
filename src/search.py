# -*- coding: utf-8 -*-
"""
YouTube-Suche mit kleinem Video-Player (mpv, im Fenster eingebettet, ohne Werbung).
Created by DeLorean23
"""
import io
import os
import queue
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor

import tkinter as tk
from tkinter import ttk

import core
from theme import BG, CARD, TEXT, DIM, resource

try:
    from PIL import Image, ImageTk
except Exception:  # pragma: no cover
    Image = ImageTk = None


class SearchWindow:
    def __init__(self, app):
        self.app = app
        self.T = app.T
        self.results = []
        self.thumbs = {}
        self.player = None
        self.current = None
        self.events = queue.Queue()
        self.pool = ThreadPoolExecutor(max_workers=6)
        self.token = 0

        w = self.win = tk.Toplevel(app.root)
        w.configure(bg=BG)
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        w.geometry("%dx%d" % (min(1180, max(900, sw - 40)), min(700, max(520, sh - 90))))
        w.minsize(860, 500)
        try:
            if core.IS_WIN:
                w.iconbitmap(resource("icon.ico"))
        except Exception:
            pass
        w.protocol("WM_DELETE_WINDOW", self.close)

        s = ttk.Style(w)
        s.configure("Search.Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT, rowheight=74,
                    borderwidth=0)
        s.map("Search.Treeview", background=[("selected", "#3a3a3a")], foreground=[("selected", TEXT)])

        outer = ttk.Frame(w, padding=(16, 12, 16, 12))
        outer.pack(fill="both", expand=True)
        top = ttk.Frame(outer)
        top.pack(fill="x")
        self.qvar = tk.StringVar()
        self.entry = ttk.Entry(top, textvariable=self.qvar, font=(app.font[0], 11))
        self.entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.entry.bind("<Return>", lambda e: self.do_search())
        app.add_context_menu(self.entry)
        self.btn_go = ttk.Button(top, style="Accent.TButton", command=self.do_search)
        self.btn_go.pack(side="left", padx=(8, 0))

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True, pady=(10, 0))
        # rechte Seite zuerst einpacken, damit Player und Knöpfe immer ganz sichtbar sind
        right = ttk.Frame(body, padding=(14, 0, 0, 0))
        right.pack(side="right", fill="y")
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        self.tree = ttk.Treeview(left, columns=("title", "channel", "dur"), show="tree headings",
                                 style="Search.Treeview", selectmode="browse")
        self.tree.column("#0", width=132, minwidth=132, stretch=False, anchor="center")
        self.tree.column("title", width=170, minwidth=120, stretch=True, anchor="w")
        self.tree.column("channel", width=100, minwidth=70, stretch=True, anchor="w")
        self.tree.column("dur", width=56, minwidth=56, stretch=False, anchor="e")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.play())
        self.tree.bind("<Return>", lambda e: self.play())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._selected())


        # Player-Fläche 16:9
        self.screen = tk.Frame(right, bg="black", width=480, height=270, highlightthickness=0)
        self.screen.pack()
        self.screen.pack_propagate(False)
        self.screen_lbl = tk.Label(self.screen, bg="black", fg=DIM, wraplength=440, justify="center")
        self.screen_lbl.pack(fill="both", expand=True)
        self.now_title = ttk.Label(right, text="", wraplength=480, justify="left", font=app.font_b)
        self.now_title.pack(anchor="w", pady=(8, 0))
        self.now_sub = ttk.Label(right, text="", style="Dim.TLabel")
        self.now_sub.pack(anchor="w")
        btns = ttk.Frame(right)
        btns.pack(anchor="w", pady=(10, 0))
        self.btn_play = ttk.Button(btns, command=self.play)
        self.btn_play.pack(side="left")
        self.btn_stop = ttk.Button(btns, command=self.stop)
        self.btn_stop.pack(side="left", padx=(8, 0))
        self.btn_dl = ttk.Button(btns, style="Accent.TButton", command=self.download)
        self.btn_dl.pack(side="left", padx=(8, 0))
        self.status = ttk.Label(outer, text="", style="Dim.TLabel")
        self.status.pack(anchor="w", pady=(8, 0))
        self.refresh_texts()
        self.entry.focus_set()
        w.after(120, self._poll)

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def refresh_texts(self):
        self.win.title(self.T("search_title") + " – Youtube Downloader")
        self.btn_go.configure(text=self.T("search_go"))
        self.btn_play.configure(text="▶  " + self.T("play"))
        self.btn_stop.configure(text="■  " + self.T("stop"))
        self.btn_dl.configure(text=self.T("dl_this"))
        self.tree.heading("title", text=self.T("col_title"))
        self.tree.heading("channel", text=self.T("col_channel"))
        self.tree.heading("dur", text=self.T("duration"))
        if self.player is None:
            self.screen_lbl.configure(text=self.T("player_hint"))

    # ------------------------------------------------------------ Suche

    def do_search(self, query=None):
        q = (query or self.qvar.get()).strip()
        if not q or not self.app.ready:
            return
        self.qvar.set(q)
        self.token += 1
        tok = self.token
        self.status.configure(text=self.T("searching"))
        self.btn_go.state(["disabled"])

        def run():
            try:
                res = core.search(self.app.tools, q)
                self.events.put(("results", tok, res))
            except Exception as e:
                self.events.put(("fail", tok, str(e)))

        threading.Thread(target=run, daemon=True).start()

    def show_results(self, res):
        self.results = res
        self.thumbs = {}
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(res):
            self.tree.insert("", "end", iid=str(i), values=(r["title"], r["channel"],
                                                             core.fmt_time(r["duration"]) if r.get("duration") else ""))
            self.pool.submit(self._load_thumb, self.token, i, r["thumb"])
        self.status.configure(text=self.T("no_results") if not res else "")
        if res:
            self.tree.selection_set("0")
            self.tree.focus("0")

    def _load_thumb(self, tok, i, url):
        if Image is None:
            return
        try:
            data = core.http_get(url, timeout=20).read()
            im = Image.open(io.BytesIO(data)).convert("RGB")
            im.thumbnail((120, 68))
            self.events.put(("thumb", tok, (i, im)))
        except Exception:
            pass

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            return None
        r = self.results[int(sel[0])]
        if self.current is None or self.player is None:
            self.now_title.configure(text=r["title"])
            self.now_sub.configure(text=r["channel"] + ("  ·  " + core.fmt_time(r["duration"]) if r.get("duration") else ""))
        return r

    # ------------------------------------------------------------ Player

    def play(self, url=None, title=None):
        r = None
        if url is None:
            r = self._selected()
            if r is None:
                return
            url, title = r["url"], r["title"]
        if not self.app.tools.has_player():
            self.screen_lbl.configure(text=self.T("player_missing") +
                                      ("\n\n" + self.app.player_error if self.app.player_error else ""))
            return
        self.stop()
        self.current = url
        self.now_title.configure(text=title or url)
        if r is not None:
            self.now_sub.configure(text=r["channel"] + ("  ·  " + core.fmt_time(r["duration"]) if r.get("duration") else ""))
        self.screen_lbl.configure(text="")
        self.win.update_idletasks()
        t = self.app.tools
        cmd = [t.mpv, "--wid=%d" % self.screen.winfo_id(), "--no-config", "--osc=yes", "--keep-open=yes",
               "--force-window=yes", "--no-terminal", "--volume=80", "--hwdec=auto-safe",
               "--ytdl-format=bv*[height<=480]+ba/b[height<=480]/b",
               "--script-opts=ytdl_hook-ytdl_path=" + t.ytdlp,
               "--title=Youtube Downloader"]
        vo = os.environ.get("YTD_MPV_VO") or ("" if core.IS_WIN else "gpu,x11")
        if vo:
            cmd.append("--vo=" + vo)
        cmd.append(url)
        try:
            self.player = subprocess.Popen(cmd, creationflags=core.NO_WINDOW, env=core.child_env(),
                                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL)
        except Exception as e:
            self.player = None
            self.screen_lbl.configure(text=str(e))

    def stop(self):
        p, self.player = self.player, None
        if p is not None and p.poll() is None:
            try:
                p.terminate()
                p.wait(5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        self.current = None
        if self.alive():
            self.screen_lbl.configure(text=self.T("player_hint"))

    def download(self):
        url = self.current
        if url is None:
            r = self._selected()
            if r is None:
                return
            url = r["url"]
        self.app.url_var.set(url)
        self.app.root.deiconify()
        self.app.root.lift()
        self.app.on_load()

    def close(self):
        self.stop()
        self.token += 1
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.win.destroy()

    # ------------------------------------------------------------ Ereignisse

    def _poll(self):
        if not self.alive():
            return
        try:
            while True:
                kind, tok, data = self.events.get_nowait()
                if tok != self.token:
                    continue
                if kind == "results":
                    self.btn_go.state(["!disabled"])
                    self.show_results(data)
                elif kind == "fail":
                    self.btn_go.state(["!disabled"])
                    self.status.configure(text=self.T("search_fail", e=data[:300]))
                elif kind == "thumb":
                    i, im = data
                    if self.tree.exists(str(i)):
                        ph = ImageTk.PhotoImage(im)
                        self.thumbs[i] = ph
                        self.tree.item(str(i), image=ph)
        except queue.Empty:
            pass
        if self.player is not None and self.player.poll() is not None:
            self.player = None  # Player beendet
        self.win.after(150, self._poll)

"""מוריד סרטונים מיוטיוב: מדביקים קישור ולוחצים "הורד"."""

import queue
import re
import threading
import unicodedata
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import imageio_ffmpeg
import yt_dlp

QUALITIES = {"1080p": 1080, "720p": 720, "480p": 480, "הגבוהה ביותר": None}
YOUTUBE_LINK = re.compile(
    r"(?<![\w.-])(?:https?://)?(?:[a-z0-9-]+\.)*(?:youtube\.com|youtu\.be)/[a-z0-9_\-./?=&%#+]+",
    re.IGNORECASE | re.ASCII,
)


def find_youtube_url(text):
    """מוצא קישור יוטיוב גם אם הועתקו איתו טקסט או תווים נסתרים."""
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    match = YOUTUBE_LINK.search(text)
    if not match:
        return None
    url = match.group()
    return url if url.lower().startswith("http") else "https://" + url


def build_options(folder, audio_only, height, progress_hook):
    options = {
        "outtmpl": str(Path(folder) / "%(title).150B [%(id)s].%(ext)s"),
        "compat_opts": {"no-certifi"},  # תעודות האבטחה של Windows (נדרש בסינון כמו נטפרי)
        "noplaylist": True,  # רק הסרטון שבקישור, לא כל הרשימה
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
        "progress_hooks": [progress_hook],
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "no_color": True,
    }
    if audio_only:
        options["format"] = "bestaudio/best"
        options["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
        ]
    else:
        options["format"] = "bv*+ba/b"
        resolution = f"res:{height}" if height else "res"
        options["format_sort"] = [resolution, "vcodec:h264", "acodec:aac"]
        options["merge_output_format"] = "mp4"
    return options


class App:
    def __init__(self, root):
        self.root = root
        self.messages = queue.Queue()

        root.title("הורדה מיוטיוב")
        root.resizable(False, False)
        frame = ttk.Frame(root, padding=16)
        frame.grid()

        ttk.Label(frame, text="הדבק כאן קישור:").grid(row=0, column=0, columnspan=2, sticky="e")
        self.url = tk.StringVar()
        entry = ttk.Entry(frame, textvariable=self.url, width=60)
        entry.grid(row=1, column=1, pady=4)
        entry.focus()
        entry.bind("<Return>", lambda _event: self.start())
        ttk.Button(frame, text="הדבק", command=self.paste).grid(row=1, column=0, padx=(0, 8))

        self.audio_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text="שמע בלבד (MP3)", variable=self.audio_only).grid(
            row=2, column=1, sticky="e"
        )

        ttk.Label(frame, text="איכות וידאו:").grid(row=3, column=1, sticky="e", pady=4)
        self.quality = tk.StringVar(value="1080p")
        ttk.Combobox(
            frame, textvariable=self.quality, values=list(QUALITIES), state="readonly", width=14
        ).grid(row=3, column=0)

        self.folder = tk.StringVar(value=str(Path.home() / "Downloads"))
        ttk.Button(frame, text="בחר תיקייה", command=self.choose_folder).grid(row=4, column=0)
        ttk.Label(frame, textvariable=self.folder, wraplength=360).grid(row=4, column=1, sticky="e")

        self.button = ttk.Button(frame, text="הורד", command=self.start)
        self.button.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(12, 6))

        self.progress = ttk.Progressbar(frame, maximum=100)
        self.progress.grid(row=6, column=0, columnspan=2, sticky="ew")
        self.status = tk.StringVar(value="מוכן")
        ttk.Label(frame, textvariable=self.status).grid(row=7, column=0, columnspan=2, pady=(6, 0))

        self.root.after(100, self.poll)

    def paste(self):
        try:
            self.url.set(self.root.clipboard_get().strip())
        except tk.TclError:
            self.status.set("אין קישור בלוח")

    def choose_folder(self):
        chosen = filedialog.askdirectory(initialdir=self.folder.get())
        if chosen:
            self.folder.set(chosen)

    def start(self):
        if str(self.button["state"]) == "disabled":
            return
        url = find_youtube_url(self.url.get())
        if not url:
            messagebox.showwarning("קישור לא תקין", "יש להדביק קישור מלא של יוטיוב.")
            return
        options = build_options(
            self.folder.get(),
            self.audio_only.get(),
            QUALITIES[self.quality.get()],
            self.on_progress,
        )
        self.button.config(state="disabled")
        self.progress["value"] = 0
        self.status.set("מתחיל...")
        threading.Thread(target=self.download, args=(url, options), daemon=True).start()

    # רץ בתהליכון נפרד: לא נוגעים כאן בחלון, רק שולחים הודעות
    def download(self, url, options):
        try:
            with yt_dlp.YoutubeDL(options) as downloader:
                downloader.download([url])
            self.messages.put(("done", None))
        except Exception as error:
            self.messages.put(("error", str(error)))

    def on_progress(self, data):
        if data["status"] == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            if total:
                self.messages.put(("progress", data.get("downloaded_bytes", 0) * 100 / total))
        elif data["status"] == "finished":
            self.messages.put(("processing", None))

    def poll(self):
        while not self.messages.empty():
            kind, value = self.messages.get()
            if kind == "progress":
                self.progress["value"] = value
                self.status.set(f"מוריד... {value:.0f}%")
            elif kind == "processing":
                self.status.set("מעבד את הקובץ...")
            elif kind == "done":
                self.progress["value"] = 100
                self.status.set("ההורדה הושלמה")
                self.url.set("")
                self.button.config(state="normal")
            elif kind == "error":
                self.status.set("ההורדה נכשלה")
                self.button.config(state="normal")
                messagebox.showerror("שגיאה", value)
        self.root.after(100, self.poll)


if __name__ == "__main__":
    window = tk.Tk()
    App(window)
    window.mainloop()

"""
SevenKeep — baixador de vídeos e músicas para igrejas adventistas.

Interface em HTML (pasta web/) exibida com pywebview.
Downloads feitos pelo yt-dlp (executável) com ffmpeg para juntar áudio/vídeo
e converter para MP3.
"""
import json
import os
import platform
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

try:
    import webview  # pywebview
except ImportError:  # permite testar a lógica sem a interface
    webview = None

APP_NAME = "SevenKeep"
APP_VERSION = "1.4.0"
APP_ID = "SevenKeep"
OLD_APP_ID = "MidiaDoCulto"  # nome provisório da primeira versão
IS_WIN = platform.system() == "Windows"
IS_MAC = platform.system() == "Darwin"


# ---------------------------------------------------------------- caminhos
def resource_dir() -> Path:
    """Pasta dos arquivos que vão junto com o programa (web/, bin/)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def data_dir() -> Path:
    """Pasta de dados do usuário (configurações, histórico, binários atualizáveis)."""
    if IS_WIN:
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif IS_MAC:
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    d = base / APP_ID
    old = base / OLD_APP_ID
    if not d.exists() and old.exists():  # traz configurações e histórico da versão anterior
        shutil.copytree(old, d)
    d.mkdir(parents=True, exist_ok=True)
    return d


YTDLP_NAME = "yt-dlp.exe" if IS_WIN else ("yt-dlp_macos" if IS_MAC else "yt-dlp")
FFMPEG_NAME = "ffmpeg.exe" if IS_WIN else "ffmpeg"
FFPROBE_NAME = "ffprobe.exe" if IS_WIN else "ffprobe"
NO_WINDOW = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW: sem janela preta


def bin_dir() -> Path:
    """Binários ficam na pasta de dados para o yt-dlp poder se atualizar sozinho."""
    d = data_dir() / "bin"
    d.mkdir(exist_ok=True)
    bundled = resource_dir() / "bin"
    for name in (YTDLP_NAME, FFMPEG_NAME, "ffprobe.exe" if IS_WIN else "ffprobe"):
        src, dst = bundled / name, d / name
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)
            if not IS_WIN:
                dst.chmod(0o755)
            if IS_MAC:  # tira a "quarentena" do macOS para o binário poder rodar
                subprocess.run(["xattr", "-d", "com.apple.quarantine", str(dst)], capture_output=True)
    return d


def ytdlp_path() -> str:
    p = bin_dir() / YTDLP_NAME
    if p.exists():
        return str(p)
    return shutil.which("yt-dlp") or str(p)


def ffmpeg_exe(name=FFMPEG_NAME) -> str:
    p = Path(ffmpeg_dir()) / name
    return str(p) if p.exists() else (shutil.which(name.replace(".exe", "")) or str(p))


def ffmpeg_dir() -> str:
    p = bin_dir() / FFMPEG_NAME
    if p.exists():
        return str(bin_dir())
    found = shutil.which("ffmpeg")
    return str(Path(found).parent) if found else str(bin_dir())


# ---------------------------------------------------------------- configurações
DEFAULT_SETTINGS = {
    "church_name": "Nome da igreja",
    "theme": "system",            # light | dark | system
    "download_dir": str(Path.home() / "Documents" / "Mídias"),
    "default_res": "1080",         # 2160 | 1440 | 1080 | 720 | 480 | 360 | best
    "audio_format": "mp3-320",     # mp3-320 | mp3-192 | mp3-128 | m4a
    "cookies_browser": "none",     # none | edge | chrome | firefox
    "auto_update": True,
    "separate_folders": True,      # Vídeos/ e Áudios/ dentro da pasta de downloads
}


class Store:
    def __init__(self):
        self.lock = threading.Lock()
        self.settings_file = data_dir() / "config.json"
        self.history_file = data_dir() / "historico.json"
        self.settings = dict(DEFAULT_SETTINGS)
        self.history = []
        self._load()

    def _load(self):
        try:
            self.settings.update(json.loads(self.settings_file.read_text("utf-8")))
        except (OSError, ValueError):
            pass
        try:
            self.history = json.loads(self.history_file.read_text("utf-8"))
        except (OSError, ValueError):
            self.history = []

    def save_settings(self, new: dict):
        with self.lock:
            for k in DEFAULT_SETTINGS:
                if k in new:
                    self.settings[k] = new[k]
            self.settings_file.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), "utf-8")
        return self.settings

    def add_history(self, item: dict):
        with self.lock:
            self.history.insert(0, item)
            self.history = self.history[:500]
            self.history_file.write_text(json.dumps(self.history, ensure_ascii=False, indent=2), "utf-8")

    def update_history(self, item_id: str, **changes):
        with self.lock:
            for h in self.history:
                if h.get("id") == item_id:
                    h.update(changes)
            self.history_file.write_text(json.dumps(self.history, ensure_ascii=False, indent=2), "utf-8")

    def remove_history(self, item_id: str):
        with self.lock:
            self.history = [h for h in self.history if h.get("id") != item_id]
            self.history_file.write_text(json.dumps(self.history, ensure_ascii=False, indent=2), "utf-8")


# ---------------------------------------------------------------- yt-dlp
STD_HEIGHTS = [2160, 1440, 1080, 720, 480, 360, 240, 144]
URL_RE = re.compile(r"^https?://\S+$", re.I)
KNOWN_HOSTS = ("youtube.com", "youtu.be", "instagram.com", "facebook.com", "fb.watch",
               "tiktok.com", "vimeo.com", "x.com", "twitter.com", "kwai.com", "dailymotion.com")


def run_ytdlp(args, cookies_browser="none", timeout=None):
    cmd = [ytdlp_path(), "--encoding", "utf-8", "--no-warnings", "--ffmpeg-location", ffmpeg_dir()]
    if cookies_browser and cookies_browser != "none":
        cmd += ["--cookies-from-browser", cookies_browser]
    cmd += args
    return subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)


def friendly_error(stderr: str) -> str:
    s = stderr.lower()
    if "login" in s or "cookies" in s or "rate-limit" in s or "private" in s:
        return ("Este vídeo pede login. Em Configurações › Login para o Instagram, escolha o "
                "navegador onde você já está conectado (e feche esse navegador antes de baixar).")
    if "unsupported url" in s:
        return "Este site ou link não é suportado."
    if "video unavailable" in s or "not available" in s:
        return "Vídeo indisponível (removido, privado ou bloqueado na sua região)."
    if "getaddrinfo" in s or "connection" in s or "timed out" in s:
        return "Sem conexão com a internet."
    if "ffmpeg" in s:
        return "O ffmpeg não foi encontrado. Rode o instalador (build) de novo."
    last = [l for l in stderr.strip().splitlines() if l.strip()]
    return (last[-1] if last else "Erro desconhecido.").replace("ERROR: ", "")




def _fmt_bytes(f: dict, duration: float) -> float:
    """Tamanho de um formato: exato, aproximado, ou estimado pela taxa de bits."""
    size = f.get("filesize") or f.get("filesize_approx")
    if size:
        return float(size)
    kbps = f.get("tbr") or f.get("vbr") or f.get("abr")
    if kbps and duration:
        return float(kbps) * 1000 / 8 * duration
    return 0.0


def _short_side(f: dict) -> int:
    h, w = int(f.get("height") or 0), int(f.get("width") or f.get("height") or 0)
    return min(h, w) if h and w else h


def summarize_info(info: dict) -> dict:
    formats = info.get("formats") or [info]
    duration = float(info.get("duration") or 0)
    videos = [f for f in formats if f.get("vcodec") not in (None, "none") and f.get("height")]
    audios = [f for f in formats if f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")]
    best_audio = max(audios, key=lambda f: (str(f.get("acodec", "")).startswith("mp4a"), f.get("abr") or 0), default=None)
    audio_bytes = _fmt_bytes(best_audio, duration) if best_audio else 0.0

    resolutions, sizes = set(), {}
    for f in videos:  # encaixa cada altura real no padrão mais próximo abaixo dela (vertical: lado menor)
        std = next((h for h in STD_HEIGHTS if _short_side(f) >= h * 0.88), None)
        if not std:
            continue
        resolutions.add(std)
        # mesmo critério do download: prefere H.264, depois o de maior taxa
        rank = (str(f.get("vcodec", "")).startswith("avc1"), f.get("tbr") or 0)
        cur = sizes.get(std)
        if cur is None or rank > cur[0]:
            v = _fmt_bytes(f, duration)
            has_audio = f.get("acodec") not in (None, "none")
            total = v + (0 if has_audio else audio_bytes) if v else 0
            sizes[std] = (rank, total)
    resolutions = sorted(resolutions, reverse=True)
    return {
        "kind": "video",
        "title": info.get("title") or "Sem título",
        "uploader": info.get("uploader") or info.get("channel") or "",
        "duration": f"{int(duration // 60)}:{int(duration % 60):02d}" if duration else "",
        "duration_s": duration,
        "thumbnail": info.get("thumbnail") or "",
        "site": info.get("extractor_key") or info.get("extractor") or "",
        "resolutions": resolutions,
        "sizes": {str(r): round(sizes[r][1]) for r in resolutions if sizes.get(r) and sizes[r][1]},
        "audio_bytes": round(audio_bytes),
    }


def summarize_playlist(info: dict, url: str, limited: bool) -> dict:
    entries = []
    for e in info.get("entries") or []:
        if not e:
            continue
        link = e.get("webpage_url") or e.get("url") or ""
        if link and not link.startswith("http"):
            link = f"https://www.youtube.com/watch?v={e.get('id') or link}"
        if not link:
            continue
        d = float(e.get("duration") or 0)
        entries.append({"title": e.get("title") or "Sem título", "url": link, "duration_s": d,
                        "duration": f"{int(d // 60)}:{int(d % 60):02d}" if d else ""})
    return {
        "ok": True, "kind": "playlist", "url": url,
        "title": info.get("title") or "Playlist",
        "uploader": info.get("uploader") or info.get("channel") or "",
        "site": info.get("extractor_key") or info.get("extractor") or "",
        "entries": entries, "limited": limited,
    }


def safe_folder_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name).strip().rstrip(".")
    return re.sub(r"\s+", " ", name)[:80] or "Playlist"


def build_download_args(job: dict, settings: dict) -> list:
    out_dir = job.get("folder") or settings["download_dir"]
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    args = ["--no-playlist", "--newline", "--no-part", "--windows-filenames",
            "-P", out_dir, "-o", "%(title).120B.%(ext)s",
            "--progress-template",
            "download:PROG|%(progress.downloaded_bytes)s|%(progress.total_bytes)s|"
            "%(progress.total_bytes_estimate)s|%(progress.speed)s|%(progress.eta)s",
            "--print", "after_move:FILE|%(filepath)s"]
    if job["mode"] == "audio":
        fmt = job.get("audio") or settings["audio_format"]
        if fmt == "m4a":
            args += ["-f", "ba[ext=m4a]/ba", "-x", "--audio-format", "m4a"]
        else:
            kbps = fmt.split("-")[1] if "-" in fmt else "320"
            args += ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", f"{kbps}K"]
        args += ["--embed-thumbnail", "--embed-metadata"]
    else:
        res = str(job.get("res") or settings["default_res"])
        # -S res:N escolhe a maior resolução até N (pelo lado menor, então vídeo vertical funciona);
        # depois prefere H.264 + M4A, que abre em qualquer PC e projetor.
        sort = "res,vcodec:h264,acodec:aac" if res == "best" else f"res:{int(res)},vcodec:h264,acodec:aac"
        args += ["-f", "bv*+ba/b", "-S", sort]
        args += ["--merge-output-format", "mp4", "--remux-video", "mp4"]
    args.append(job["url"])
    return args


def unique_path(p: Path) -> Path:
    if not p.exists():
        return p
    i = 2
    while True:
        cand = p.with_name(f"{p.stem} ({i}){p.suffix}")
        if not cand.exists():
            return cand
        i += 1


def media_duration(path: str) -> float:
    try:
        r = subprocess.run([ffmpeg_exe(FFPROBE_NAME), "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", path], capture_output=True, timeout=30,
                           creationflags=NO_WINDOW)
        return float(r.stdout.decode().strip())
    except Exception:
        return 0.0


def human_bytes(n):
    try:
        n = float(n)
    except (TypeError, ValueError):
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024
    return f"{n:.1f} TB".replace(".", ",")


def parse_progress(line: str):
    """Lê 'PROG|baixado|total|estimado|velocidade|eta' e devolve um dicionário."""
    parts = line.strip().split("|")
    if len(parts) != 6 or parts[0] != "PROG":
        return None

    def num(x):
        try:
            return float(x)
        except ValueError:
            return None
    done, total, est, speed, eta = (num(p) for p in parts[1:])
    total = total or est
    pct = (done / total * 100) if (done is not None and total) else None
    eta_txt = ""
    if eta:
        eta = int(eta)
        eta_txt = f"{eta // 60} min {eta % 60:02d} s" if eta >= 60 else f"{eta} s"
    return {
        "percent": round(pct, 1) if pct is not None else None,
        "done": human_bytes(done), "total": human_bytes(total),
        "speed": (human_bytes(speed) + "/s") if speed else "", "eta": eta_txt,
    }


AUDIO_EXTS = {"mp3", "m4a", "aac", "wav", "wma", "ogg", "oga", "opus", "flac", "aif", "aiff"}
VIDEO_EXTS = {"mp4", "m4v", "mov", "avi", "mkv", "wmv", "webm", "flv", "mpg", "mpeg", "3gp", "ts"}
CONVERT_FORMATS = {
    # vídeo
    "mp4": {"kind": "video", "label": "MP4"}, "mov": {"kind": "video", "label": "MOV"},
    "mkv": {"kind": "video", "label": "MKV"}, "avi": {"kind": "video", "label": "AVI"},
    "wmv": {"kind": "video", "label": "WMV"},
    # áudio
    "mp3": {"kind": "audio", "label": "MP3"}, "m4a": {"kind": "audio", "label": "M4A"},
    "wav": {"kind": "audio", "label": "WAV"}, "wma": {"kind": "audio", "label": "WMA"},
    "ogg": {"kind": "audio", "label": "OGG"}, "flac": {"kind": "audio", "label": "FLAC"},
}
KIND_FOLDER = {"video": "Vídeos", "audio": "Áudios"}


def media_kind(path: str) -> str:
    return "audio" if Path(path).suffix.lower().lstrip(".") in AUDIO_EXTS else "video"


def kind_dir(base: str, kind: str, settings: dict) -> str:
    """Pasta de destino: base/Vídeos ou base/Áudios quando a separação está ligada."""
    if settings.get("separate_folders", True):
        return str(Path(base) / KIND_FOLDER[kind])
    return str(base)


def probe_streams(path: str) -> dict:
    try:
        r = subprocess.run([ffmpeg_exe(FFPROBE_NAME), "-v", "error", "-show_entries", "stream=codec_type,codec_name",
                            "-of", "json", path], capture_output=True, timeout=30, creationflags=NO_WINDOW)
        streams = json.loads(r.stdout.decode("utf-8", "replace")).get("streams", [])
    except Exception:
        streams = []
    v = next((x.get("codec_name") for x in streams if x.get("codec_type") == "video"), None)
    a = next((x.get("codec_name") for x in streams if x.get("codec_type") == "audio"), None)
    return {"video": v, "audio": a}


def convert_args(fmt: str, streams: dict, settings: dict, fast: bool) -> list:
    """Parâmetros do ffmpeg para cada formato. fast=True só troca o 'envelope' (sem recodificar)."""
    v, a = streams.get("video"), streams.get("audio")
    if fmt in ("mp3", "m4a", "wav", "wma", "ogg", "flac"):
        base = ["-vn", "-map_metadata", "0"]
        if fmt == "mp3":
            af = settings.get("audio_format", "mp3-320")
            kbps = af.split("-")[1] if af.startswith("mp3-") else "320"
            return base + ["-c:a", "libmp3lame", "-b:a", f"{kbps}k"]
        if fmt == "m4a":
            return base + (["-c:a", "copy"] if fast and a == "aac" else ["-c:a", "aac", "-b:a", "256k"])
        return base + {"wav": ["-c:a", "pcm_s16le"], "wma": ["-c:a", "wmav2", "-b:a", "192k"],
                       "ogg": ["-c:a", "libvorbis", "-q:a", "6"], "flac": ["-c:a", "flac"]}[fmt]
    if fmt == "mkv" and fast:
        return ["-map", "0:v?", "-map", "0:a?", "-c", "copy"]
    if fmt in ("mp4", "mov") and fast and v in ("h264", "hevc", "mpeg4") and a in (None, "aac", "mp3", "alac"):
        return ["-map", "0:v?", "-map", "0:a?", "-c", "copy"] + (["-movflags", "+faststart"] if fmt == "mp4" else [])
    if fmt in ("mp4", "mov", "mkv"):
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k"] + (["-movflags", "+faststart"] if fmt == "mp4" else [])
    if fmt == "avi":
        return ["-c:v", "mpeg4", "-q:v", "3", "-c:a", "libmp3lame", "-b:a", "192k"]
    if fmt == "wmv":
        return ["-c:v", "wmv2", "-q:v", "3", "-c:a", "wmav2", "-b:a", "192k"]
    raise ValueError(fmt)


def quality_label(job: dict, settings: dict) -> str:
    if job["mode"] == "convert" and job.get("fmt"):
        fmt = job["fmt"]
        if fmt == "mp3":
            af = settings.get("audio_format", "mp3-320")
            return f"MP3 · {af.split('-')[1] if af.startswith('mp3-') else '320'} kbps"
        return CONVERT_FORMATS[fmt]["label"]
    if job["mode"] in ("audio", "convert"):
        fmt = job.get("audio") or settings["audio_format"]
        return "M4A" if fmt == "m4a" else f"MP3 · {fmt.split('-')[-1]} kbps"
    res = str(job.get("res") or settings["default_res"])
    return "Melhor disponível" if res == "best" else f"{res}p"


# ---------------------------------------------------------------- fila
class Downloader:
    def __init__(self, store: Store, emit):
        self.store = store
        self.emit = emit  # função que manda eventos para a interface
        self.q = queue.Queue()
        self.jobs = {}      # id -> job
        self.order = []     # ids na ordem
        self.current = None
        self.proc = None
        threading.Thread(target=self._worker, daemon=True).start()

    def public_jobs(self):
        return [self.jobs[i] for i in self.order if i in self.jobs]

    def add(self, job: dict):
        job = dict(job)
        job.update(id=uuid.uuid4().hex[:10], status="queued", stage="Aguardando",
                   progress=None, error="", file="")
        self.jobs[job["id"]] = job
        self.order.append(job["id"])
        self.q.put(job["id"])
        self.emit("jobs", self.public_jobs())
        return job

    def cancel(self, job_id: str):
        job = self.jobs.get(job_id)
        if not job:
            return False
        if job["status"] == "queued":
            job["status"] = "canceled"
        elif job["status"] == "running" and self.proc:
            job["status"] = "canceled"
            try:
                self.proc.terminate()
            except OSError:
                pass
        self.emit("jobs", self.public_jobs())
        return True

    def clear_finished(self):
        self.order = [i for i in self.order if self.jobs[i]["status"] in ("queued", "running")]
        self.emit("jobs", self.public_jobs())

    def _worker(self):
        while True:
            job_id = self.q.get()
            job = self.jobs.get(job_id)
            if not job or job["status"] != "queued":
                continue
            self.current = job_id
            try:
                self._run(job)
            except Exception as e:  # nunca derrubar a fila
                job.update(status="error", error=str(e))
            self.current, self.proc = None, None
            self.emit("jobs", self.public_jobs())

    def _run(self, job):
        if job["mode"] == "convert":
            return self._convert(job)
        s = self.store.settings
        job.update(status="running", stage="Preparando…")
        self.emit("jobs", self.public_jobs())
        cmd = [ytdlp_path(), "--encoding", "utf-8", "--ffmpeg-location", ffmpeg_dir()]
        if s.get("cookies_browser", "none") != "none":
            cmd += ["--cookies-from-browser", s["cookies_browser"]]
        cmd += build_download_args(job, s)
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     creationflags=NO_WINDOW)
        err_lines = []
        threading.Thread(target=lambda: err_lines.extend(
            l.decode("utf-8", "replace") for l in self.proc.stderr), daemon=True).start()
        parts, last_emit = 0, 0.0
        for raw in self.proc.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            if line.startswith("PROG|"):
                p = parse_progress(line)
                if p:
                    job["progress"] = p
                    if time.time() - last_emit > 0.3:
                        self.emit("jobs", self.public_jobs())
                        last_emit = time.time()
            elif "Destination:" in line and line.startswith("[download]"):
                parts += 1
                if job["mode"] == "audio":
                    job["stage"] = "Baixando áudio…"
                else:
                    job["stage"] = "Baixando vídeo…" if parts == 1 else "Baixando áudio…"
                job["progress"] = None
            elif line.startswith("[Merger]") or line.startswith("[VideoRemuxer]"):
                job["stage"], job["progress"] = "Juntando vídeo e áudio…", None
            elif line.startswith("[ExtractAudio]"):
                job["stage"], job["progress"] = "Convertendo para " + ("M4A" if job.get("audio") == "m4a" else "MP3") + "…", None
            elif line.startswith("FILE|"):
                job["file"] = line[5:]
            if line.startswith("["):
                self.emit("jobs", self.public_jobs())
        code = self.proc.wait()
        if job["status"] == "canceled":
            job["stage"] = "Cancelado"
            return
        if code != 0 or not job["file"]:
            job.update(status="error", stage="Erro", error=friendly_error("".join(err_lines)))
            return
        job.update(status="done", stage="Pronto", progress={"percent": 100})
        quality = quality_label(job, s)
        item = {"id": job["id"], "title": job.get("title") or Path(job["file"]).stem,
                "file": job["file"], "mode": job["mode"], "quality": quality,
                "site": job.get("site", ""), "date": datetime.now().isoformat(timespec="seconds")}
        self.store.add_history(item)
        self.emit("done", item)


    def _convert(self, job):
        """Converte um arquivo que já está no computador (sem internet)."""
        s = self.store.settings
        src = Path(job["src"])
        fmt = job.get("fmt") or ("m4a" if job.get("audio") == "m4a" else "mp3")
        job["fmt"] = fmt
        kind = CONVERT_FORMATS[fmt]["kind"]
        label = CONVERT_FORMATS[fmt]["label"]
        job.update(status="running", stage=f"Convertendo para {label}…")
        self.emit("jobs", self.public_jobs())
        if not src.exists():
            job.update(status="error", stage="Erro", error="O arquivo não foi encontrado. Ele pode ter sido movido ou apagado.")
            return
        base = Path(s["download_dir"])
        try:  # se o original está na pasta do SevenKeep, o convertido vai para Vídeos/ ou Áudios/
            src.resolve().relative_to(base.resolve())
            out_dir = Path(kind_dir(str(base), kind, s))
        except ValueError:
            out_dir = src.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        out = unique_path(out_dir / f"{src.stem}.{fmt}")
        streams = probe_streams(str(src))
        if kind == "video" and not streams.get("video") and streams.get("audio"):
            job.update(status="error", stage="Erro", error="Este arquivo é só áudio, não dá para virar vídeo.")
            return
        if kind == "audio" and not streams.get("audio") and streams.get("video"):
            job.update(status="error", stage="Erro", error="Este vídeo não tem áudio.")
            return
        total = media_duration(str(src))
        err_text = ""
        for fast in (True, False):  # tenta primeiro sem recodificar (rápido); se não der, recodifica
            args = convert_args(fmt, streams, s, fast)
            if not fast and args == convert_args(fmt, streams, s, True):
                break
            if not fast:
                job["stage"] = f"Convertendo para {label}… (recodificando, pode demorar)"
            code, err_text = self._run_ffmpeg(job, src, out, args, total)
            if job["status"] == "canceled":
                job["stage"] = "Cancelado"
                try:
                    out.unlink()
                except OSError:
                    pass
                return
            if code == 0 and out.exists() and out.stat().st_size > 0:
                break
            try:
                out.unlink()
            except OSError:
                pass
        if not out.exists():
            last = [l for l in err_text.splitlines() if l.strip()]
            job.update(status="error", stage="Erro", error="Não foi possível converter: " + (last[-1] if last else "erro desconhecido."))
            return
        job.update(status="done", stage="Pronto", progress={"percent": 100}, file=str(out))
        item = {"id": job["id"], "title": job.get("title") or src.stem, "file": str(out), "mode": kind,
                "quality": quality_label(job, s), "site": "Convertido",
                "date": datetime.now().isoformat(timespec="seconds")}
        self.store.add_history(item)
        self.emit("done", item)

    def _run_ffmpeg(self, job, src, out, args, total):
        cmd = [ffmpeg_exe(), "-hide_banner", "-nostdin", "-y", "-i", str(src), *args,
               "-progress", "pipe:1", "-nostats", str(out)]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        err_lines = []
        t = threading.Thread(target=lambda: err_lines.extend(
            l.decode("utf-8", "replace") for l in self.proc.stderr), daemon=True)
        t.start()
        last_emit = 0.0
        for raw in self.proc.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    done = int(line.split("=")[1]) / 1_000_000
                except ValueError:
                    continue
                if total and time.time() - last_emit > 0.3:
                    job["progress"] = {"percent": round(min(done / total * 100, 99.9), 1), "done": "", "total": "",
                                       "speed": "", "eta": ""}
                    self.emit("jobs", self.public_jobs())
                    last_emit = time.time()
        code = self.proc.wait()
        t.join(timeout=2)
        return code, "".join(err_lines)


def move_to_trash(path: Path):
    """Manda para a Lixeira (Windows) / Lixo (Mac), sem apagar de vez."""
    try:
        from send2trash import send2trash
        send2trash(str(path))
        return
    except ImportError:
        pass
    if IS_MAC:
        r = subprocess.run(["osascript", "-e",
                            f'tell application "Finder" to delete POSIX file "{path}"'], capture_output=True)
        if r.returncode == 0:
            return
    raise RuntimeError("Não foi possível mandar para a Lixeira")


LEGAL_DOCS = ("LICENSE", "THIRD_PARTY_LICENSES", "TERMS_OF_USE", "PRIVACY_POLICY")


def legal_file(name: str):
    """Documentos legais que acompanham o programa (pasta legal/), funcionam sem internet."""
    if name not in LEGAL_DOCS:
        return None
    for base in (resource_dir(), Path(sys.executable).parent, Path(sys.executable).parent.parent / "Resources"):
        p = base / "legal" / f"{name}.txt"
        if p.exists():
            return p
    return None


# ---------------------------------------------------------------- API para a interface
def open_path(path: str):
    if IS_WIN:
        os.startfile(path)  # noqa
    elif IS_MAC:
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def reveal_path(path: str):
    if IS_WIN:
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    elif IS_MAC:
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", str(Path(path).parent)])


class Api:
    def __init__(self):
        self._window = None
        self._store = Store()
        self._dl = Downloader(self._store, self._emit)
        self._engine = {"version": "", "status": "checking"}

    # eventos -> JS
    def _emit(self, kind, payload):
        if self._window:
            try:
                self._window.evaluate_js(f"window.onAppEvent && window.onAppEvent({json.dumps(kind)}, {json.dumps(payload, ensure_ascii=False)})")
            except Exception:
                pass

    # chamados pelo JS
    def init(self):
        return {"settings": self._store.settings, "history": self._store.history,
                "jobs": self._dl.public_jobs(), "engine": self._engine, "app": APP_NAME,
                "platform": platform.system()}

    def save_settings(self, new):
        return self._store.save_settings(new)

    def read_clipboard(self):
        text = ""
        try:
            if IS_WIN:
                text = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                                      capture_output=True, timeout=3, creationflags=NO_WINDOW
                                      ).stdout.decode("utf-8", "replace")
            elif IS_MAC:
                text = subprocess.run(["pbpaste"], capture_output=True, timeout=3).stdout.decode("utf-8", "replace")
        except Exception:
            text = ""
        text = text.strip().splitlines()[0].strip() if text.strip() else ""
        return text if URL_RE.match(text) else ""

    def get_info(self, url, mode="auto"):
        """mode: auto (vídeo; ou playlist se o link for só de playlist) | playlist."""
        url = (url or "").strip()
        if not URL_RE.match(url):
            return {"ok": False, "error": "Isso não parece um link. Copie o endereço completo do vídeo."}
        list_id = (re.search(r"[?&]list=([\w-]+)", url) or [None, None])[1]
        is_mix = bool(list_id and list_id.startswith("RD"))  # "Mix" do YouTube: quase infinito
        if mode == "playlist":
            args = ["-J", "--flat-playlist", "--yes-playlist"]
            if is_mix:
                args += ["--playlist-end", "50"]
            if "youtube.com/watch" in url and list_id and not is_mix:
                url = f"https://www.youtube.com/playlist?list={list_id}"
        else:
            args = ["-J", "--no-playlist", "--flat-playlist"]
        try:
            r = run_ytdlp(args + [url], self._store.settings.get("cookies_browser"), timeout=90)
        except FileNotFoundError:
            return {"ok": False, "error": "O motor de download (yt-dlp) não foi encontrado. Rode o instalador de novo."}
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "O site demorou demais para responder. Tente de novo."}
        if r.returncode != 0:
            return {"ok": False, "error": friendly_error(r.stderr.decode("utf-8", "replace"))}
        try:
            info = json.loads(r.stdout.decode("utf-8", "replace"))
        except ValueError:
            return {"ok": False, "error": "Não foi possível ler as informações do vídeo."}
        if info.get("_type") == "playlist":
            data = summarize_playlist(info, url, limited=is_mix)
            if not data["entries"]:
                return {"ok": False, "error": "Essa playlist está vazia ou é privada."}
            return data
        data = summarize_info(info)
        data.update(ok=True, url=url, has_list=bool(list_id), is_mix=is_mix)
        return data

    def start_playlist(self, items, options):
        """Coloca vários vídeos da playlist na fila com as mesmas opções."""
        folder = options.get("folder") or self._store.settings["download_dir"]
        folder = kind_dir(folder, "audio" if options["mode"] == "audio" else "video", self._store.settings)
        if options.get("subfolder") and options.get("playlist_title"):
            folder = str(Path(folder) / safe_folder_name(options["playlist_title"]))
        jobs = []
        for it in items:
            jobs.append(self._dl.add({"url": it["url"], "title": it.get("title"), "site": options.get("site", ""),
                                      "mode": options["mode"], "res": options.get("res"),
                                      "audio": options.get("audio"), "folder": folder}))
        return {"ok": True, "count": len(jobs), "folder": folder}

    def read_legal(self, name):
        p = legal_file(name)
        if not p:
            return {"ok": False}
        return {"ok": True, "text": p.read_text("utf-8-sig", "replace")}

    def open_legal(self, name):
        p = legal_file(name)
        if p:
            open_path(str(p))
            return True
        return False

    def open_url(self, url):
        import webbrowser
        if url.startswith("mailto:") or url.startswith("https://"):
            webbrowser.open(url)
            return True
        return False

    def app_info(self):
        return {"name": APP_NAME, "version": APP_VERSION}

    def start_download(self, job):
        job = dict(job)
        base = job.get("folder") or self._store.settings["download_dir"]
        job["folder"] = kind_dir(base, "audio" if job.get("mode") == "audio" else "video", self._store.settings)
        return self._dl.add(job)

    def convert_files(self, items, fmt):
        """items: [{path, title}] — coloca cada conversão na fila."""
        if fmt not in CONVERT_FORMATS:
            return {"ok": False, "error": "Formato desconhecido."}
        jobs, skipped = [], []
        for it in items or []:
            p = it.get("path") or ""
            if not p or not Path(p).exists():
                skipped.append(it.get("title") or Path(p).name)
                continue
            if CONVERT_FORMATS[fmt]["kind"] == "video" and media_kind(p) == "audio":
                skipped.append(it.get("title") or Path(p).name)
                continue
            jobs.append(self._dl.add({"mode": "convert", "src": p, "fmt": fmt,
                                      "title": it.get("title") or Path(p).stem}))
        return {"ok": bool(jobs), "count": len(jobs), "skipped": skipped,
                "error": "" if jobs else "Nenhum arquivo pôde ser convertido."}

    def file_kind(self, path):
        return media_kind(path or "")

    def organize_files(self):
        """Move os arquivos antigos da Biblioteca para Vídeos/ e Áudios/."""
        s = self._store.settings
        base = Path(s["download_dir"]).resolve()
        moved, skipped = 0, 0
        for h in list(self._store.history):
            p = Path(h.get("file", ""))
            if not p.is_file():
                continue
            try:
                rel = p.resolve().relative_to(base)
            except ValueError:
                skipped += 1  # fora da pasta do SevenKeep: não mexe
                continue
            if rel.parts and rel.parts[0] in KIND_FOLDER.values():
                continue  # já organizado
            kind = "audio" if (h.get("mode") == "audio" or media_kind(str(p)) == "audio") else "video"
            dest = unique_path(base / KIND_FOLDER[kind] / rel)
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(dest))
            except OSError:
                skipped += 1  # ex.: arquivo aberto em outro programa
                continue
            self._store.update_history(h["id"], file=str(dest))
            moved += 1
            parent = p.parent  # remove pastas antigas que ficaram vazias (ex.: de playlists)
            while parent != base and parent.is_dir() and not any(parent.iterdir()):
                try:
                    parent.rmdir()
                except OSError:
                    break
                parent = parent.parent
        return {"ok": True, "moved": moved, "skipped": skipped}

    def convert_to_audio(self, path, title=None):  # compatibilidade
        fmt = "m4a" if self._store.settings["audio_format"] == "m4a" else "mp3"
        r = self.convert_files([{"path": path, "title": title}], fmt)
        return {"ok": r["ok"], "error": r.get("error", ""), "job": {"title": title or Path(path or "").stem}}

    def choose_video_file(self):
        if not self._window:
            return ""
        kind = webview.FileDialog.OPEN if hasattr(webview, "FileDialog") else webview.OPEN_DIALOG
        res = self._window.create_file_dialog(
            kind, directory=self._store.settings["download_dir"],
            file_types=("Vídeos e áudios (*.mp4;*.mkv;*.mov;*.webm;*.avi;*.m4v;*.wmv;*.mp3;*.m4a;*.wav;*.wma;*.ogg;*.flac;*.aac;*.opus)",
                        "Todos os arquivos (*.*)"))
        if not res:
            return ""
        return res[0] if isinstance(res, (list, tuple)) else res

    def cancel(self, job_id):
        return self._dl.cancel(job_id)

    def clear_finished(self):
        self._dl.clear_finished()
        return True

    def choose_folder(self):
        if not self._window:
            return ""
        folder_kind = webview.FileDialog.FOLDER if hasattr(webview, "FileDialog") else webview.FOLDER_DIALOG
        res = self._window.create_file_dialog(folder_kind, directory=self._store.settings["download_dir"])
        return res[0] if res else ""

    def open_file(self, path):
        if path and Path(path).exists():
            open_path(path)
            return True
        return False

    def show_in_folder(self, path):
        if path and Path(path).exists():
            reveal_path(path)
            return True
        if path and Path(path).parent.exists():
            open_path(str(Path(path).parent))
            return True
        return False

    def open_download_dir(self):
        d = Path(self._store.settings["download_dir"])
        d.mkdir(parents=True, exist_ok=True)
        open_path(str(d))
        return True

    def history(self):
        for h in self._store.history:
            p = Path(h.get("file", ""))
            h["exists"] = p.is_file()
            try:
                h["size"] = p.stat().st_size if h["exists"] else 0
            except OSError:
                h["size"] = 0
        return self._store.history

    def remove_from_history(self, item_id):
        self._store.remove_history(item_id)
        return True

    def remove_items(self, ids, delete_files=False):
        """Tira itens da Biblioteca e, se pedido, manda os arquivos para a Lixeira."""
        ids = set(ids or [])
        trashed, errors = 0, []
        for h in list(self._store.history):
            if h.get("id") not in ids:
                continue
            if delete_files:
                p = Path(h.get("file", ""))
                if p.is_file():
                    try:
                        move_to_trash(p)
                        trashed += 1
                    except Exception:
                        errors.append(h.get("title") or p.name)
                        continue  # não some da lista se o arquivo não foi apagado
            self._store.remove_history(h["id"])
        return {"ok": not errors, "removed": len(ids) - len(errors), "trashed": trashed, "errors": errors}

    def check_engine(self, update=True):
        """Lê a versão do yt-dlp e, se pedido, atualiza para a mais nova."""
        def work():
            self._engine["status"] = "updating" if update else "checking"
            self._emit("engine", self._engine)
            try:
                if update:
                    subprocess.run([ytdlp_path(), "-U"], capture_output=True, timeout=120, creationflags=NO_WINDOW)
                v = subprocess.run([ytdlp_path(), "--version"], capture_output=True, timeout=20,
                                   creationflags=NO_WINDOW).stdout.decode().strip()
                self._engine.update(version=v, status="ok" if v else "missing")
            except Exception:
                self._engine.update(status="missing")
            self._emit("engine", self._engine)
        threading.Thread(target=work, daemon=True).start()
        return True


def main():
    if webview is None:
        print("Instale o pywebview: pip install pywebview")
        sys.exit(1)
    api = Api()
    index = resource_dir() / "web" / "index.html"
    bg = "#F4F6F9" if api._store.settings.get("theme") == "light" else "#0E1621"
    window = webview.create_window(APP_NAME, str(index), js_api=api, width=1180, height=800,
                                   min_size=(820, 600), background_color=bg)
    api._window = window
    def on_start():
        try:  # fecha a tela de abertura da versão "exe único"
            import pyi_splash  # type: ignore
            pyi_splash.close()
        except Exception:
            pass
        api.check_engine(update=bool(api._store.settings.get("auto_update", True)))
    webview.start(on_start, debug="--debug" in sys.argv)


if __name__ == "__main__":
    main()

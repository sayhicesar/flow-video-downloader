#!/usr/bin/env python3
"""Flow Downloader: a tiny cobalt-style web app that runs on this Mac.

Paste a link -> yt-dlp downloads it -> ffmpeg makes sure it is H.264/AAC MP4
(what Google Flow accepts) -> the browser downloads the file.

Runs on http://localhost:8765 only (not reachable from other machines).
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

PORT = int(os.environ.get("FLOW_DL_PORT", "8765"))
HERE = Path(__file__).resolve().parent
WORK = Path.home() / "Library" / "Caches" / "FlowDownloader"
KEEP_SECONDS = 3600  # finished files are deleted after an hour

BIN_DIRS = ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"]
os.environ["PATH"] = ":".join(BIN_DIRS + [os.environ.get("PATH", "")])


def tool(name):
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"{name} tidak ditemukan. Jalankan: brew install {name}")
    return path


jobs = {}
lock = threading.Lock()


def set_job(jid, **kw):
    with lock:
        jobs[jid].update(kw)


def probe(path, stream, field):
    out = subprocess.run(
        [tool("ffprobe"), "-v", "error", "-select_streams", stream,
         "-show_entries", f"stream={field}", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True)
    return out.stdout.strip().splitlines()[0] if out.stdout.strip() else ""


def duration(path):
    out = subprocess.run(
        [tool("ffprobe"), "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def clean_name(stem):
    stem = re.sub(r"[^\w .()\[\]-]+", " ", stem, flags=re.UNICODE)
    return re.sub(r"\s+", " ", stem).strip()[:90] or "video"


def run_job(jid, url):
    d = WORK / jid
    d.mkdir(parents=True, exist_ok=True)
    try:
        set_job(jid, msg="Mengambil info video…", pct=2)
        cmd = [
            tool("yt-dlp"), "--no-playlist", "--newline", "--no-colors",
            "-f", "bv*[vcodec^=avc1][height<=1920]+ba[ext=m4a]/b[vcodec^=avc1]/bv*+ba/b",
            "--merge-output-format", "mp4",
            "--progress-template", "download:PROG %(progress.downloaded_bytes)s %(progress.total_bytes)s %(progress.total_bytes_estimate)s",
            "-o", str(d / "%(title).80B [%(id)s].%(ext)s"),
            "--", url,
        ]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        part, last_err = 0, ""
        for line in p.stdout:
            line = line.strip()
            if line.startswith("[download] Destination"):
                part += 1
            elif line.startswith("PROG"):
                bits = line.split()[1:]
                done = float(bits[0]) if bits[0] != "NA" else 0
                total = next((float(b) for b in bits[1:] if b != "NA"), 0)
                if total:
                    frac = min(done / total, 1)
                    lo, hi = (5, 70) if part <= 1 else (70, 85)
                    set_job(jid, msg="Mengunduh…", pct=round(lo + (hi - lo) * frac))
            elif line.startswith("ERROR"):
                last_err = line.replace("ERROR: ", "")
        if p.wait() != 0:
            raise RuntimeError(last_err or "yt-dlp gagal")

        src = next((f for f in d.iterdir() if f.suffix in (".mp4", ".mkv", ".webm", ".mov")), None)
        if not src:
            raise RuntimeError("Tidak ada file yang terunduh")
        out = d / "out" / (clean_name(src.stem) + ".mp4")
        out.parent.mkdir(exist_ok=True)

        vc, pix = probe(src, "v:0", "codec_name"), probe(src, "v:0", "pix_fmt")
        ac = probe(src, "a:0", "codec_name")
        ok = vc == "h264" and pix == "yuv420p" and ac in ("", "aac")
        if ok:
            set_job(jid, msg="Merapikan file…", pct=95)
            subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(src), "-c", "copy",
                            "-movflags", "+faststart", str(out)], check=True)
        else:
            set_job(jid, msg=f"Mengonversi {vc.upper()} ke H.264…", pct=86)
            total = duration(src) or 1
            ff = subprocess.Popen(
                [tool("ffmpeg"), "-v", "error", "-y", "-i", str(src),
                 "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1,fps='min(source_fps,60)'",
                 "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-crf", "18",
                 "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                 "-progress", "pipe:1", "-nostats", str(out)],
                stdout=subprocess.PIPE, text=True)
            for line in ff.stdout:
                if line.startswith("out_time_us=") and line.strip()[12:].isdigit():
                    frac = min(int(line.strip()[12:]) / 1e6 / total, 1)
                    set_job(jid, pct=round(86 + 13 * frac))
            if ff.wait() != 0:
                raise RuntimeError("Konversi ffmpeg gagal")
        src.unlink(missing_ok=True)
        set_job(jid, state="done", msg="Selesai", pct=100, file=str(out), name=out.name,
                size=out.stat().st_size, done_at=time.time())
    except Exception as e:  # noqa: BLE001 - report any failure to the page
        set_job(jid, state="error", msg=str(e)[:300], done_at=time.time())


def janitor():
    while True:
        time.sleep(300)
        now = time.time()
        with lock:
            old = [j for j, v in jobs.items() if v.get("done_at") and now - v["done_at"] > KEEP_SECONDS]
            for j in old:
                jobs.pop(j)
        for j in old:
            shutil.rmtree(WORK / j, ignore_errors=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _local_only(self):
        # Block other websites (CSRF) and DNS-rebinding: only our own page may talk to us.
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        allowed = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
        if host not in allowed or (origin and origin.split("://", 1)[-1] not in allowed):
            self.send_error(403)
            return False
        return True

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._local_only():
            return
        if self.path in ("/", "/index.html"):
            body = (HERE / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif m := re.fullmatch(r"/api/jobs/([0-9a-f]{32})", self.path):
            with lock:
                job = dict(jobs.get(m[1], {}))
            if not job:
                return self._json({"error": "not found"}, 404)
            job.pop("file", None)
            self._json(job)
        elif m := re.fullmatch(r"/api/file/([0-9a-f]{32})", self.path):
            with lock:
                job = dict(jobs.get(m[1], {}))
            path = Path(job.get("file", ""))
            if job.get("state") != "done" or not path.is_file():
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(path.stat().st_size))
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(path.name)}")
            self.end_headers()
            with path.open("rb") as f:
                shutil.copyfileobj(f, self.wfile)
        else:
            self.send_error(404)

    def do_POST(self):
        if not self._local_only():
            return
        if self.path != "/api/jobs":
            return self.send_error(404)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            url = json.loads(self.rfile.read(min(n, 10000)) or b"{}").get("url", "").strip()
        except (ValueError, json.JSONDecodeError):
            url = ""
        if not re.match(r"^https?://\S+$", url):
            return self._json({"error": "Link tidak valid"}, 400)
        jid = uuid.uuid4().hex
        with lock:
            jobs[jid] = {"state": "running", "msg": "Mulai…", "pct": 1, "url": url}
        threading.Thread(target=run_job, args=(jid, url), daemon=True).start()
        self._json({"id": jid})


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=janitor, daemon=True).start()
    print(f"Flow Downloader: http://localhost:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()

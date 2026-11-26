import argparse
import json
import re
import shutil
import socket
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Lock
from types import SimpleNamespace
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from uuid import uuid4

from gerar_shorts import process

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "shorts-web"
MODEL = "gemma3:4b"
MAX_BYTES = 4 * 1024**3


class Studio(ThreadingHTTPServer):
    allow_reuse_address = False

    def __init__(self, port):
        super().__init__(("127.0.0.1", port), Handler)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.slots = BoundedSemaphore(1)
        self.lock = Lock()
        self.jobs = {}

    def generate(self, job_id, upload, sources, settings):
        target = RESULTS / job_id
        try:
            duration = process(sources, target, settings)
            update = {"status": "pronto", "duracao": duration}
        except Exception as error:
            update = {"status": "erro", "mensagem": str(error)[:1600]}
        finally:
            try:
                upload.cleanup()
            finally:
                self.slots.release()
        with self.lock:
            self.jobs[job_id].update(update)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(90)

    def log_message(self, *_):
        pass

    def authorize(self):
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if host in hosts and origin in {None, f"http://{host}"}:
            return True
        self.send_error(403)
        return False

    def payload(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def serve_file(self, path, mime, download=False):
        with path.open("rb") as source:
            length = path.stat().st_size
            start, end = 0, length - 1
            header = self.headers.get("Range")
            if header:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
                if match and match[1]:
                    start = int(match[1])
                    end = min(end, int(match[2])) if match[2] else end
                elif match and match[2]:
                    start = max(0, length - int(match[2]))
                else:
                    start = length
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{length}")
                    self.end_headers()
                    return
            self.send_response(206 if header else 200)
            self.send_header("Content-Type", mime)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if header:
                self.send_header("Content-Range", f"bytes {start}-{end}/{length}")
            if download:
                self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
            self.end_headers()
            source.seek(start)
            remaining = end - start + 1
            while remaining:
                chunk = source.read(min(remaining, 256 * 1024))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (ConnectionError, TimeoutError):
                    break
                remaining -= len(chunk)

    def do_GET(self):
        if not self.authorize():
            return
        route = urlsplit(self.path)
        if route.path == "/":
            self.serve_file(ROOT / "studio.html", "text/html; charset=utf-8")
            return
        if route.path == "/api/ambiente":
            try:
                with urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as response:
                    models = json.load(response)["models"]
                available = any(m.get("name") == MODEL for m in models)
            except (OSError, URLError, ValueError, KeyError):
                available = False
            ffmpeg = all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe"))
            self.payload(200, {"ia": available, "ffmpeg": ffmpeg, "modelo": MODEL})
            return
        match = re.fullmatch(r"/api/jobs/([0-9a-f]{32})(?:/(short\.mp4))?",
                             route.path)
        if match:
            job_id, asset = match.groups()
            if asset is None:
                with self.server.lock:
                    job = dict(self.server.jobs.get(job_id, {}))
                if job:
                    self.payload(200, job)
                    return
            else:
                path = RESULTS / job_id / asset
                if path.is_file():

                    self.serve_file(path, "video/mp4", download="baixar" in parse_qs(route.query))
                    return
        self.payload(404, {"mensagem": "Arquivo ou processamento não encontrado."})

    def do_POST(self):
        if not self.authorize():
            return
        route = urlsplit(self.path)
        if route.path != "/api/jobs" or self.headers.get("X-Shorts-Studio") != "1":
            self.payload(403, {"mensagem": "Envio não autorizado."})
            return
        params = parse_qs(route.query)
        names = params.get("nome", [])
        try:
            sizes = [int(value) for value in params.get("tamanho", [])]
            length = int(self.headers.get("Content-Length", "0"))
            seconds = int(params.get("segundos", ["45"])[0])
        except ValueError:
            self.payload(400, {"mensagem": "Tamanho ou duração inválidos."})
            return
        framing = params.get("enquadramento", ["inteiro"])[0]
        if (not 1 <= len(names) <= 4 or len(sizes) != len(names)
                or any(not 0 < size <= MAX_BYTES for size in sizes) or sum(sizes) != length
                or not 1 <= seconds <= 59 or framing not in {"inteiro", "preencher"}):
            self.payload(400, {"mensagem": "Selecione de um a quatro vídeos de até 4 GB cada e duração de 1 a 59 segundos."})
            return
        if not self.server.slots.acquire(blocking=False):
            self.payload(429, {"mensagem": "Já há uma montagem em andamento."})
            return

        upload = None
        job_id = uuid4().hex
        try:
            upload = TemporaryDirectory()
            sources = []
            for index, (name, size) in enumerate(zip(names, sizes), 1):
                suffix = Path(name).suffix
                if not re.fullmatch(r"\.[a-zA-Z0-9]{1,12}", suffix):
                    suffix = ".video"
                source = Path(upload.name) / f"video_{index}{suffix}"
                with source.open("wb") as output:
                    remaining = size
                    while remaining:
                        chunk = self.rfile.read(min(remaining, 1024 * 1024))
                        if not chunk:
                            raise OSError("O envio dos vídeos foi interrompido.")
                        output.write(chunk)
                        remaining -= len(chunk)
                sources.append(source)
            settings = SimpleNamespace(segundos=seconds, enquadramento=framing, modelo=MODEL,
                                       sem_ia=params.get("sem_ia") == ["1"])
            with self.server.lock:
                self.server.jobs[job_id] = {"status": "processando"}
            self.server.pool.submit(self.server.generate, job_id, upload, sources, settings)
        except (OSError, RuntimeError) as error:
            if upload is not None:
                upload.cleanup()
            self.server.slots.release()
            with self.server.lock:
                self.server.jobs.pop(job_id, None)
            try:
                self.payload(400, {"mensagem": str(error)})
            except (ConnectionError, socket.timeout):
                pass
            return
        self.payload(202, {"id": job_id})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Interface web local do gerador de Shorts.")
    parser.add_argument("--porta", type=int, default=8765)
    parser.add_argument("--abrir", action="store_true")
    args = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    with Studio(args.porta) as studio:
        url = f"http://127.0.0.1:{studio.server_port}"
        print(f"Abra {url}", flush=True)
        if args.abrir:
            webbrowser.open(url)
        try:
            studio.serve_forever()
        except KeyboardInterrupt:
            print("Encerrando após os processamentos em andamento.")
        finally:
            studio.pool.shutdown()





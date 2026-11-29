"""Servir le Studio local et lancer un rapport à la demande."""

import argparse
import json
import logging
import re
import webbrowser
from contextlib import suppress
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
from os import environ, fstat
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.parse import unquote, urlsplit

from sql_report_agent.cli import report

ROOT = Path(__file__).resolve().parents[1]
STUDIO_FILES = {
    "index.html",
    "style.css",
    "demo.js",
    "syntax.js",
    "studio.js",
    "rapport.html",
    "rapport.css",
    "rapport.js",
}
REPORT_LOCK = Lock()
MAX_BODY_BYTES = 32_768
MAX_QUESTION_LENGTH = 4_000


class StudioHandler(BaseHTTPRequestHandler):
    def _local_host(self) -> bool:
        host = self.headers.get("Host")
        expected = {f"{name}:{self.server.server_port}" for name in ("127.0.0.1", "localhost")}
        if self.server.server_port == 80:
            expected.update(("127.0.0.1", "localhost"))
        return host in expected

    def _json_error(self, status: HTTPStatus, message: str) -> None:
        body = json.dumps({"error": message}).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if not self._local_host():
            self.send_error(HTTPStatus.FORBIDDEN)
            return

        path = unquote(urlsplit(self.path).path)
        if path in {"/", "/studio/"}:
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", "/studio/index.html")
            self.end_headers()
            return

        _, _, relative = path.partition("/")
        folder, _, name = relative.partition("/")
        allowed = (folder == "studio" and name in STUDIO_FILES) or (
            folder == "runs" and (name == "studio-index.js" or name.endswith(".jsonl.js"))
        )
        if not allowed:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        directory = ROOT / folder
        file = (directory / name).resolve()
        if not file.is_relative_to(directory) or not file.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content_type = "text/javascript" if file.suffix == ".js" else guess_type(file.name)[0]
        self._send_file(file, f"{content_type}; charset=utf-8")

    def do_POST(self) -> None:
        origin = self.headers.get("Origin")
        if not self._local_host() or origin not in {None, f"http://{self.headers['Host']}"}:
            self._json_error(HTTPStatus.FORBIDDEN, "Cette demande doit venir du Studio local.")
            return
        if self.path != "/studio/api/rapport":
            self._json_error(HTTPStatus.NOT_FOUND, "Service introuvable.")
            return
        if self.headers.get_content_type() != "application/json":
            self._json_error(
                HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Envoie une demande au format JSON."
            )
            return
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[1-9][0-9]{0,4}", length) or int(length) > MAX_BODY_BYTES:
            self._json_error(HTTPStatus.BAD_REQUEST, "La taille de la demande est invalide.")
            return
        try:
            self.connection.settimeout(15)
            payload = json.loads(self.rfile.read(int(length)).decode("utf-8"))
        except (ValueError, TimeoutError, RecursionError):
            self._json_error(HTTPStatus.BAD_REQUEST, "La demande est illisible.")
            return

        question = payload.get("question") if isinstance(payload, dict) else None
        if not isinstance(question, str) or not 0 < len(question.strip()) <= MAX_QUESTION_LENGTH:
            self._json_error(HTTPStatus.BAD_REQUEST, "Saisis une demande de 1 à 4 000 caractères.")
            return
        if not REPORT_LOCK.acquire(blocking=False):
            self._json_error(
                HTTPStatus.SERVICE_UNAVAILABLE, "Un rapport est déjà en cours. Réessaie."
            )
            return

        try:
            with TemporaryDirectory(prefix="studio-rapport-") as temp:
                output = Path(temp) / "rapport.pdf"
                try:
                    report(
                        [
                            "--out",
                            str(output),
                            "--db",
                            str(ROOT / "data" / "olist.db"),
                            "--runs-dir",
                            str(ROOT / "runs"),
                            "--",
                            question.strip(),
                        ]
                    )
                except (SystemExit, Exception):
                    logging.exception("Échec de la génération du rapport du Studio")
                    self._json_error(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        "Le rapport n’a pas pu être généré. Consulte le terminal du Studio.",
                    )
                    return
                self._send_file(output, "application/pdf", download=True)
        finally:
            REPORT_LOCK.release()

    def _send_file(self, path: Path, content_type: str, *, download: bool = False) -> None:
        with path.open("rb") as file:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(fstat(file.fileno()).st_size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            if download:
                self.send_header("Content-Disposition", 'attachment; filename="rapport.pdf"')
            self.end_headers()
            copyfileobj(file, self.wfile)


def _load_env_file(path: Path) -> None:
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = re.fullmatch(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)", line)
        if not match:
            continue
        name, value = match.groups()
        quoted = re.fullmatch(r"(['\"])(.*?)\1\s*(?:#.*)?", value)
        value = quoted[2] if quoted else re.split(r"\s+#", value, maxsplit=1)[0].rstrip()
        environ.setdefault(name, value)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--env-file", type=Path, help="Charger les variables du fichier .env.")
    parser.add_argument("--open-browser", action="store_true", help="Ouvrir la page de demande.")
    args = parser.parse_args()
    if args.env_file is not None:
        _load_env_file(args.env_file)
    with ThreadingHTTPServer(("127.0.0.1", args.port), StudioHandler) as server:
        url = f"http://127.0.0.1:{server.server_port}/studio/rapport.html"
        print(f"Studio : {url}", flush=True)
        if args.open_browser:
            with suppress(webbrowser.Error):
                webbrowser.open(url)
        with suppress(KeyboardInterrupt):
            server.serve_forever()


if __name__ == "__main__":
    main()

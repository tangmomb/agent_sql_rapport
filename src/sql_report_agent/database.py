"""Configurer la source des rapports et ouvrir son tunnel SSH si nécessaire."""

import re
import socket
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from os import environ
from pathlib import Path
from subprocess import DEVNULL, Popen, TimeoutExpired
from time import monotonic, sleep

from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.errors import ProgrammingError

from sql_report_agent.tools.postgres import PostgresTools
from sql_report_agent.tools.sql import SqlToolError


def load_env_file(path: Path) -> None:
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = re.fullmatch(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z_0-9]*)\s*=\s*(.*)", line)
        if not match:
            continue
        name, value = match.groups()
        quoted = re.fullmatch(r"(['\"])(.*?)\1\s*(?:#.*)?", value)
        value = quoted[2] if quoted else re.split(r"\s+#", value, maxsplit=1)[0].rstrip()
        environ.setdefault(name, value)


@contextmanager
def ssh_tunnel(host: str, remote_port: int) -> Iterator[int]:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        local_port = listener.getsockname()[1]
    with Popen(
        [
            "ssh",
            "-NT",
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "ExitOnForwardFailure=yes",
            "-o",
            "ConnectTimeout=10",
            "-L",
            f"127.0.0.1:{local_port}:127.0.0.1:{remote_port}",
            "--",
            host,
        ],
        stdin=DEVNULL,
        stdout=DEVNULL,
    ) as process:
        try:
            deadline = monotonic() + 10
            while process.poll() is None and monotonic() < deadline:
                try:
                    with socket.create_connection(("127.0.0.1", local_port), timeout=0.25):
                        break
                except OSError:
                    sleep(0.1)
            else:
                raise SqlToolError(f"Impossible d'ouvrir le tunnel SSH vers {host}.")
            yield local_port
        finally:
            if process.poll() is None:
                process.terminate()
                with suppress(TimeoutExpired):
                    process.wait(timeout=2)
                if process.poll() is None:
                    process.kill()


@contextmanager
def report_database() -> Iterator[PostgresTools]:
    dsn = environ.get("REPORT_DATABASE_URL")
    if not dsn:
        raise SqlToolError("Renseigner REPORT_DATABASE_URL pour accéder à rag_ionis.")
    try:
        options = conninfo_to_dict(dsn)
    except (ValueError, ProgrammingError):
        raise SqlToolError("REPORT_DATABASE_URL est invalide.") from None
    if options.get("dbname") != "rag_ionis":
        raise SqlToolError("REPORT_DATABASE_URL doit désigner la base rag_ionis.")
    ssh_host = environ.get("REPORT_SSH_HOST")
    if not ssh_host:
        yield PostgresTools(dsn)
        return
    try:
        remote_port = int(options.get("port") or "5432")
    except ValueError:
        raise SqlToolError("Le port de REPORT_DATABASE_URL est invalide.") from None
    with ssh_tunnel(ssh_host, remote_port) as local_port:
        yield PostgresTools(
            make_conninfo(dsn, host="127.0.0.1", hostaddr="127.0.0.1", port=local_port)
        )

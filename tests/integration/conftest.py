import os
import signal
import socket
import subprocess
import time

import httpx
import pytest

BINARY = bytes(range(256))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _stop(proc: subprocess.Popen) -> None:
    """Stop the server's whole process group: SIGINT first, then SIGKILL.

    Robyn ignores SIGTERM, and `uv run` puts the server in a child process.
    """
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGINT)
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


@pytest.fixture(scope="session")
def live_server(tmp_path_factory):
    root = tmp_path_factory.mktemp("live")
    web = root / "web"
    (web / "_app").mkdir(parents=True)
    (web / "index.html").write_text("<html><body>DD-INDEX</body></html>")
    (web / "_app" / "app.js").write_text("console.log('DD-ASSET');")
    (web / "_app" / "blob.png").write_bytes(BINARY)
    port = _free_port()
    config = root / "config.toml"
    config.write_text(
        f'port = {port}\ndata_dir = "{root / "data"}"\nweb_dir = "{web}"\n'
    )
    log_path = root / "server.log"
    with log_path.open("wb") as log:
        proc = subprocess.Popen(
            [
                "uv",
                "run",
                "diction-diary",
                "serve",
                "--config",
                str(config),
                "--dev-fakes",
            ],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 20
        while True:
            if proc.poll() is not None:
                pytest.fail(f"server exited early:\n{log_path.read_text()}")
            try:
                httpx.get(f"{base}/api/health", timeout=1)
                break
            except httpx.TransportError:
                if time.monotonic() > deadline:
                    pytest.fail(f"server not up after 20 s:\n{log_path.read_text()}")
                time.sleep(0.2)
        yield base
    finally:
        _stop(proc)

import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest

from toolfit.data import load_catalog


@pytest.fixture(scope="session")
def fixture_dir():
    return Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def catalog(fixture_dir):
    return load_catalog(fixture_dir)


@contextmanager
def run_server(fixture_dir, log_path, allowed_origins):
    with socket.socket() as port_probe:
        port_probe.bind(("127.0.0.1", 0))
        port = port_probe.getsockname()[1]

    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "DATA_DIR": str(fixture_dir), "HOST": "127.0.0.1", "PORT": str(port)}
    env.pop("MCP_ALLOWED_ORIGINS", None)
    if allowed_origins is not None:
        env["MCP_ALLOWED_ORIGINS"] = allowed_origins
    with log_path.open("w") as log:
        process = subprocess.Popen([sys.executable, "-m", "toolfit"], env=env, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 10
            while process.poll() is None and time.monotonic() < deadline:
                try:
                    with urlopen(f"{url}/healthz", timeout=0.5) as response:
                        assert response.status == 200
                    break
                except URLError:
                    time.sleep(0.05)
            else:
                pytest.fail(f"툴핏 서버 시작 실패\n{log_path.read_text()}")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


@pytest.fixture(scope="session")
def server_factory(fixture_dir, tmp_path_factory):
    def start(allowed_origins=None):
        return run_server(fixture_dir, tmp_path_factory.mktemp("server") / "toolfit.log", allowed_origins)

    return start


@pytest.fixture(scope="session")
def server_url(server_factory):
    with server_factory() as url:
        yield url

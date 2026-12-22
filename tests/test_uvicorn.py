"""Check the CLI against a separate Uvicorn process serving the bundled demo lab."""

import json
import os
import secrets
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI, Header, HTTPException
from typer.testing import CliRunner

from idor_check.cli import app

generic_app = FastAPI()


@generic_app.get("/items/{item_id}")
def read_item(item_id: str, authorization: str = Header(...)) -> dict:
    """Return the item to account_1, deny account_2, and reject unknown tokens."""
    token = authorization.removeprefix("Bearer ")
    if item_id != "1":
        raise HTTPException(status_code=404)
    if token == "account_1-token":
        return {"owner": "account_1", "data": "secret"}
    if token == "account_2-token":
        raise HTTPException(status_code=403)
    raise HTTPException(status_code=401)


@pytest.fixture
def local_lab(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Start a fake lab and yield its temporary config. Startup errors fail the test."""
    # Reserve a fresh loopback port so the test never touches a developer's running lab.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        address = f"http://127.0.0.1:{listener.getsockname()[1]}"
        example = Path("config.uvicorn.yaml").read_text()
        path = tmp_path / "local.yaml"
        path.write_text(example.replace("http://127.0.0.1:8000", address))
        descriptor = listener.fileno()
        command = [sys.executable, "-m", "uvicorn", "lab.app:app", "--fd", str(descriptor)]
        # The subprocess needs both lab tokens in its environment.
        monkeypatch.setenv("LAB_MODE", "vulnerable")
        monkeypatch.setenv("LAB_ACCOUNT_1_TOKEN", "account_1-secret")
        monkeypatch.setenv("LAB_ACCOUNT_2_TOKEN", "account_2-secret")
        with subprocess.Popen(command, pass_fds=(descriptor,)) as server:
            try:
                monkeypatch.setenv("LAB_MODE", "secure")
                monkeypatch.chdir(tmp_path)
                yield path
            finally:
                server.terminate()
                server.wait(timeout=10)


@pytest.fixture
def generic_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Start a minimal API with no /_lab/proof and yield its config."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        address = f"http://127.0.0.1:{port}"
        path = tmp_path / "generic.yaml"
        path.write_text(
            f"base_url: {address}\n"
            'allowed_hosts: ["127.0.0.1"]\n'
            "accounts:\n"
            "  - name: account_1\n"
            "    token: account_1-token\n"
            "  - name: account_2\n"
            "    token: account_2-token\n"
            "cases:\n"
            "  - path_template: /items/{id}\n"
            '    resource_id: "1"\n'
            "    owner: account_1\n"
            "    is_public: false\n"
        )
        descriptor = listener.fileno()
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "tests.test_uvicorn:generic_app",
            "--fd",
            str(descriptor),
        ]
        with subprocess.Popen(command, pass_fds=(descriptor,)) as server:
            try:
                monkeypatch.chdir(tmp_path)
                yield path
            finally:
                server.terminate()
                server.wait(timeout=10)


def test_cli_checks_the_separately_running_lab(local_lab: Path) -> None:
    """Use the Uvicorn fixture path. Return nothing or fail if server results are missing."""
    # Only the separate server is vulnerable. A fallback would report zero findings.
    result = CliRunner().invoke(app, ["run", str(local_lab)])
    assert result.exit_code == 0, result.output
    report = Path("report.json").read_text()
    assert json.loads(report)["findings"] == 2
    assert "local target" in result.output
    for name in ("LAB_ACCOUNT_1_TOKEN", "LAB_ACCOUNT_2_TOKEN"):
        assert os.environ[name] not in result.output + report


def test_mismatched_server_credentials_stop_the_run(
    local_lab: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Change one token for a demo run. Return nothing or fail if proof is skipped."""
    # Mark the separate Uvicorn instance as a bundled demo so the proof check runs.
    settings = local_lab.read_text().replace("start_lab: false", "start_lab: true")
    local_lab.write_text(settings)
    monkeypatch.setenv("LAB_ACCOUNT_2_TOKEN", secrets.token_hex())
    result = CliRunner().invoke(app, ["run", str(local_lab)])
    assert result.exit_code == 1
    assert "Cannot verify" in result.output
    assert os.environ["LAB_ACCOUNT_2_TOKEN"] not in result.output
    assert not Path("report.json").exists()


def test_generic_local_api_works_without_lab_proof(generic_api: Path) -> None:
    """Use a minimal local API. Return nothing or fail if the proof endpoint is required."""
    result = CliRunner().invoke(app, ["run", str(generic_api)])
    assert result.exit_code == 0, result.output
    report = Path("report.json").read_text()
    assert json.loads(report)["findings"] == 0


def test_generic_local_api_rejected_when_not_in_allowed_hosts(
    generic_api: Path,
) -> None:
    """Remove the host from allowed_hosts. Return nothing or fail if the request proceeds."""
    text = generic_api.read_text().replace(
        'allowed_hosts: ["127.0.0.1"]', 'allowed_hosts: ["localhost"]'
    )
    generic_api.write_text(text)
    result = CliRunner().invoke(app, ["run", str(generic_api)])
    assert result.exit_code == 1
    assert "allowed_hosts" in result.output
    assert not Path("report.json").exists()


def test_bundled_demo_still_passes_lab_proof(local_lab: Path) -> None:
    """Mark the server as a demo. Return nothing or fail if proof verification breaks."""
    settings = local_lab.read_text().replace("start_lab: false", "start_lab: true")
    local_lab.write_text(settings)
    result = CliRunner().invoke(app, ["run", str(local_lab)])
    assert result.exit_code == 0, result.output
    report = Path("report.json").read_text()
    assert json.loads(report)["findings"] == 2


def test_allowed_localhost_alias_reaches_verified_lab(
    local_lab: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Use the fixture and a second alias. Return nothing or fail if lab access is blocked."""
    # Route localhost to the disposable lab and restrict it to its assigned port.
    uvicorn_url = "http://127.0.0.1:8000"
    alias = "http://localhost:" + uvicorn_url.split(":")[-1]
    settings = local_lab.read_text().replace(uvicorn_url, alias)
    local_lab.write_text(settings + "\nallowed_hosts: ['127.0.0.1', 'localhost']\n")
    result = CliRunner().invoke(app, ["run", str(local_lab)])
    assert result.exit_code == 0
    assert "findings: 2" in result.output

"""Run the deployment scripts beside a stand-in for Docker that only notes its calls."""

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="The scripts run on the Linux server"
)
root = Path(__file__).resolve().parents[2]
Script = Callable[..., subprocess.CompletedProcess[str]]


@pytest.fixture
def script(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Script:
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text('#!/bin/sh\necho "$*" >> "$CALLS"\n')
    docker.chmod(0o755)
    for release in ("new", "old"):
        (tmp_path / "state" / "releases" / release).mkdir(parents=True)
    for name, value in {
        "PATH": f"{docker.parent}:{os.environ['PATH']}",
        "CALLS": tmp_path / "calls",
        "TORI_DEPLOY_DIR": tmp_path / "state",
        "TORI_ENV_FILE": "/dev/null",
    }.items():
        monkeypatch.setenv(name, str(value))

    def call(path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [path, *arguments],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    return call


def test_a_second_rollback_does_not_bring_the_newer_release_back(
    script: Script, tmp_path: Path
) -> None:
    active = tmp_path / "state" / "active"
    active.write_text("new\nold\n")
    first = script(root / "rollback.sh")
    assert first.returncode == 0, first.stderr
    assert active.read_text() == "old\n\n"

    # It would start without its migrations, on a database that may have been
    # restored to the older release since.
    (tmp_path / "calls").unlink()
    second = script(root / "rollback.sh")
    assert second.returncode == 1
    assert "./deploy.sh" in second.stderr
    assert active.read_text() == "old\n\n"
    assert not (tmp_path / "calls").exists()

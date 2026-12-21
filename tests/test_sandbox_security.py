import io
import tarfile
from unittest.mock import MagicMock

import pytest
from requests.exceptions import ReadTimeout

from backend.config import settings
from backend.services.sandbox_runner import (
    DockerSandboxRunner,
    build_code_tar,
    normalize_output,
    truncate_bytes,
)


def _make_mock_docker(exit_code=0, stdout=b"8\n", stderr=b"", oom_killed=False, wait_exc=None):
    container = MagicMock()
    container.id = "mock-container-1"
    container.attrs = {"State": {"OOMKilled": oom_killed}}
    if wait_exc is not None:
        container.wait.side_effect = wait_exc
    else:
        container.wait.return_value = {"StatusCode": exit_code}
    container.logs.side_effect = lambda stdout=True, stderr=False: (stdout and _stdout) or (stderr and _stderr) or b""
    _stdout = stdout
    _stderr = stderr

    client = MagicMock()
    client.containers.create.return_value = container
    return client, container


def test_build_code_tar_contents_and_permissions():
    tar_bytes = build_code_tar({"main.py": "print(42)\n", "input.txt": "1 2\n", ".ready": "1"})
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r") as tar:
        names = tar.getnames()
        assert names == ["main.py", "input.txt", ".ready"]
        member = tar.getmember("main.py")
        assert member.mode == 0o644
        assert member.uid == 65534
        assert member.gid == 65534
        assert tar.extractfile("main.py").read() == b"print(42)\n"


def test_normalize_and_truncate():
    assert normalize_output("8  \r\n9\t\r\n\r\n") == "8\n9"
    text, truncated = truncate_bytes(b"x" * 100, 20)
    assert truncated is True
    assert len(text) == 20


def test_mocked_sandbox_hardening_and_verdicts():
    # AC + exact hardening flags verified
    client, container = _make_mock_docker(exit_code=0, stdout=b"8\r\n")
    runner = DockerSandboxRunner(client=client)
    res = runner.execute_single_test("python", "print(8)", "3 5\n", "8\n", 2000, 128)
    assert res.status == "AC"
    kwargs = client.containers.create.call_args.kwargs
    assert kwargs["network_mode"] == "none"
    assert kwargs["read_only"] is True
    assert kwargs["cap_drop"] == ["ALL"]
    assert kwargs["security_opt"] == ["no-new-privileges:true"]
    assert kwargs["user"] == "65534:65534"
    assert kwargs["mem_limit"] == "128m"
    assert kwargs["memswap_limit"] == "128m"
    assert kwargs["pids_limit"] == settings.SANDBOX_PIDS_LIMIT
    assert kwargs["labels"] == {"managed_by": "coding-exam-portal"}
    assert "CODE_B64" in kwargs["environment"]
    assert "INPUT_B64" in kwargs["environment"]
    container.remove.assert_called_once_with(force=True)

    # WA
    client, container = _make_mock_docker(exit_code=0, stdout=b"9\n")
    runner = DockerSandboxRunner(client=client)
    assert runner.execute_single_test("python", "print(9)", "3 5\n", "8\n", 2000, 128).status == "WA"
    container.remove.assert_called_once_with(force=True)

    # TLE
    client, container = _make_mock_docker(wait_exc=ReadTimeout("timed out"))
    runner = DockerSandboxRunner(client=client)
    assert runner.execute_single_test("python", "while True: pass", "", "8\n", 500, 128).status == "TLE"
    container.remove.assert_called_once_with(force=True)

    # MLE
    client, container = _make_mock_docker(exit_code=137, oom_killed=True)
    runner = DockerSandboxRunner(client=client)
    assert runner.execute_single_test("python", "a='x'*10**9", "", "8\n", 2000, 64).status == "MLE"
    container.remove.assert_called_once_with(force=True)

    # RE
    client, container = _make_mock_docker(exit_code=1, stdout=b"", stderr=b"ZeroDivisionError")
    runner = DockerSandboxRunner(client=client)
    res = runner.execute_single_test("python", "print(1/0)", "", "8\n", 2000, 128)
    assert res.status == "RE"
    assert "ZeroDivisionError" in res.stderr
    container.remove.assert_called_once_with(force=True)


def _live_docker_available() -> bool:
    runner = DockerSandboxRunner()
    if not runner.ping():
        return False
    try:
        client = runner._get_client()
        client.images.get(settings.SANDBOX_PYTHON_IMAGE)
        client.images.get(settings.SANDBOX_JS_IMAGE)
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _live_docker_available(), reason="Docker daemon or sandbox runner images unavailable")
def test_live_docker_sandbox_security():
    runner = DockerSandboxRunner()

    # Python AC
    r = runner.execute_single_test("python", "a,b=map(int,input().split());print(a+b)", "3 5\n", "8\n", 2000, 128)
    assert r.status == "AC"

    # JS AC
    r = runner.execute_single_test(
        "javascript",
        "const fs=require('fs');const [a,b]=fs.readFileSync(0,'utf8').trim().split(/\\s+/).map(Number);console.log(a+b);",
        "4 7\n",
        "11\n",
        2000,
        128,
    )
    assert r.status == "AC"

    # Infinite loop -> TLE
    r = runner.execute_single_test("python", "while True: pass", "", "", 1000, 128)
    assert r.status == "TLE"

    # Memory bomb -> MLE
    r = runner.execute_single_test("python", "x = 'a' * (500 * 1024 * 1024)", "", "", 2000, 64)
    assert r.status == "MLE"

    # Network blocked -> RE (or TLE if DNS hangs under network_mode=none)
    r = runner.execute_single_test(
        "python",
        "import urllib.request; urllib.request.urlopen('http://example.com', timeout=1)",
        "",
        "",
        3000,
        128,
    )
    assert r.status in ("RE", "TLE")

"""
The test-ID plugin (tests/_plugins/test_ids.py) and the commands built on it:
a malformed ID or an unregistered marker stops the run, and `make test ID=…`
and `./verify.sh <IDs>` run only those cases.

The command tests run the repo's own commands in a nested run, so they need
the checkout around backend/ (make, Docker, the .venv): CI's backend
container only has backend/, and skips them.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
NESTED = "VETTED_NESTED_RUN"

needs_checkout = pytest.mark.skipif(
    not (REPO / "verify.sh").exists() or not shutil.which("make") or not shutil.which("docker"),
    reason="needs the whole checkout, make and Docker (CI's backend container has none of them)",
)
# If filtering broke, a nested run would be the whole suite, this test
# included: the skip keeps it from running itself again, and again.
not_nested = pytest.mark.skipif(bool(os.environ.get(NESTED)), reason="the nested run of this test")


def _run(*command: str) -> tuple[int, str]:
    result = subprocess.run(
        command, cwd=REPO, env={**os.environ, NESTED: "1"},
        capture_output=True, text=True, timeout=300,
    )
    return result.returncode, result.stdout + result.stderr


@pytest.mark.test_id("PLT-001")
@needs_checkout
@not_nested
def test_make_test_id_runs_only_that_case() -> None:
    returncode, output = _run("make", "-s", "test", "ID=PLT-002")

    assert returncode == 0, output
    for bad_id in ("PLT-2", "plt-002", "PLATFORM-002"):
        assert f"test_a_malformed_id_stops_the_run[{bad_id}] PASSED" in output
    assert "3 passed" in output
    assert "deselected" in output
    assert "test_make_test_id_runs_only_that_case" not in output


@pytest.mark.test_id("PLT-002")
@pytest.mark.parametrize("bad_id", ["PLT-2", "plt-002", "PLATFORM-002"])
def test_a_malformed_id_stops_the_run(pytester: pytest.Pytester, bad_id: str) -> None:
    pytester.makepyfile(
        test_marked=f"""
        import pytest

        @pytest.mark.test_id("{bad_id}")
        def test_something():
            pass
        """
    )
    result = pytester.runpytest("-p", "tests._plugins.test_ids", "-p", "no:asyncio")

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines([f"*test_marked.py::test_something: '{bad_id}' isn't a test ID*"])


@pytest.mark.test_id("PLT-003")
def test_an_unregistered_marker_fails_the_run(pytester: pytest.Pytester) -> None:
    # The suite's own pytest.ini, so this fails if --strict-markers leaves it.
    pytester.makeini((BACKEND / "pytest.ini").read_text())
    pytester.makepyfile(
        test_typo="""
        import pytest

        @pytest.mark.test_idd("PLT-001")
        def test_something():
            pass
        """
    )
    result = pytester.runpytest()

    assert result.ret != pytest.ExitCode.OK
    result.stdout.fnmatch_lines(["*'test_idd' not found in `markers` configuration option*"])


@pytest.mark.test_id("PLT-004")
@needs_checkout
@not_nested
def test_verify_sh_runs_the_syntax_check_then_only_that_case() -> None:
    returncode, output = _run("./verify.sh", "PLT-003")

    assert returncode == 0, output
    assert "syntax ok" in output
    assert output.index("syntax ok") < output.index("test session starts")
    assert "test_an_unregistered_marker_fails_the_run PASSED" in output
    assert "1 passed" in output
    assert "deselected" in output
    # No admin test carries it, so neither admin suite runs.
    assert "vitest" not in output.lower()
    assert "playwright" not in output.lower()


@pytest.mark.test_id("PLT-005")
def test_test_id_fails_when_no_test_carries_it(pytester: pytest.Pytester) -> None:
    # Deselecting everything would otherwise pass as "nothing failed".
    pytester.makepyfile(
        test_marked="""
        import pytest

        @pytest.mark.test_id("PLT-001")
        def test_something():
            pass
        """
    )
    result = pytester.runpytest("-p", "tests._plugins.test_ids", "-p", "no:asyncio", "--test-id", "PLT-999")

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*no test carries PLT-999*"])


@pytest.mark.test_id("PLT-005")
@needs_checkout
def test_verify_sh_fails_on_an_id_no_test_carries() -> None:
    # This file names PLT-999 (here, and in the test above) without any test
    # carrying it: verify.sh asks the test runners, so a mention isn't a test.
    returncode, output = _run("./verify.sh", "PLT-999")

    assert returncode != 0
    assert "no test carries PLT-999" in output
    assert "syntax ok" not in output
    assert "test session starts" not in output

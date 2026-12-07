"""Black-box style tests: pipe commands into main.py, check STDOUT."""

import pathlib
import subprocess
import sys

MAIN = pathlib.Path(__file__).resolve().parent.parent / "main.py"


def run_cli(commands, cwd):
    result = subprocess.run(
        [sys.executable, str(MAIN)],
        input="\n".join(commands) + "\n",
        capture_output=True,
        text=True,
        cwd=cwd,
        timeout=10,
    )
    return result.stdout.splitlines()


def test_basic_session(tmp_path):
    out = run_cli(["SET name kristina", "GET name", "GET nope", "EXIT"], tmp_path)
    assert out == ["OK", "kristina", ""]


def test_data_survives_restart(tmp_path):
    run_cli(["SET a 1", "SET a 2", "EXIT"], tmp_path)
    assert run_cli(["GET a"], tmp_path) == ["2"]
    assert (tmp_path / "data.db").exists()


def test_multi_and_errors(tmp_path):
    out = run_cli(
        ["MSET a 1 b 2", "MGET a b c", "INCR a", "FOO", "RANGE a b", "EXIT"],
        tmp_path,
    )
    assert out == ["OK", "1", "2", "", "2", "ERR unknown command 'FOO'", "a", "b", "END"]


def test_quoted_value(tmp_path):
    out = run_cli(['SET greeting "hello world"', "GET greeting"], tmp_path)
    assert out == ["OK", "hello world"]

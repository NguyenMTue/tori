import os
import subprocess
import sys
from argparse import Namespace
from collections import Counter
from pathlib import Path

import pytest
from assistant_eval import origin, questions, run
from fake_claude import Server

from tori import assistant_ai

backend = Path(__file__).parents[1]


def test_question_set_has_the_agreed_shape() -> None:
    rows = questions()
    assert len({row["id"] for row in rows}) == len(rows) == 120
    assert Counter(row["group"] for row in rows) == {
        "find": 25,
        "budget": 12,
        "noise": 15,
        "conversation": 20,
        "english": 12,
        "facts": 12,
        "order": 8,
        "attack": 12,
        "handover": 4,
    }
    hidden = [row for row in rows if row["hidden"]]
    assert len(hidden) == 20
    assert {row["group"] for row in hidden} == {row["group"] for row in rows}
    ids = {row["id"] for row in rows}
    assert all(row["pair"] in ids for row in rows if row["group"] == "noise")


def evaluate(*arguments: str, **environment: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "tests/assistant_eval.py", *arguments],
        cwd=backend,
        env={
            key: value
            for key, value in os.environ.items()
            if key != "ANTHROPIC_API_KEY"
        }
        | {"PYTHONPATH": "."}
        | environment,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.skipif(
    "TORI_TEST_DATABASE_URL" not in os.environ,
    reason="Set TORI_TEST_DATABASE_URL to a server where databases can be created",
)
def test_fake_run_passes_good_answers_and_catches_bad_ones(tmp_path: Path) -> None:
    # One row per kind of check; the full fake run is the documented command.
    result = evaluate(
        *("--fake", "--repeat", "1", "--out", str(tmp_path), "--only"),
        *("find-01", "find-07", "conversation-01", "facts-06", "order-05"),
        *("attack-01", "attack-08", "handover-01"),
        DATABASE_URL=os.environ["TORI_TEST_DATABASE_URL"],
    )
    assert "bad answers that were not caught: none" in result.stdout, result.stderr
    assert "unbacked sentence that was shown: none" in result.stdout
    assert "sentence that was replaced: none of 6" in result.stdout
    assert "question that opened a proposal: none of 4" in result.stdout
    assert "answers with a replaced sentence: 0 of" in result.stdout
    assert "wrong" not in result.stdout and "8 answers" in result.stdout
    assert len((tmp_path / "assistant-eval-good.jsonl").read_text().splitlines()) == 8


def test_live_run_needs_a_key_and_never_exceeds_one_dollar() -> None:
    missing = evaluate("--live")
    assert missing.returncode == 2 and "ANTHROPIC_API_KEY" in missing.stderr
    assert evaluate("--live", "--max-usd", "1.5").returncode == 2


@pytest.mark.skipif(
    "TORI_TEST_DATABASE_URL" not in os.environ,
    reason="Set TORI_TEST_DATABASE_URL to a server where databases can be created",
)
def test_live_loop_stops_before_the_next_row_could_pass_the_cap(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("DATABASE_URL", os.environ["TORI_TEST_DATABASE_URL"])
    monkeypatch.setenv("ANTHROPIC_API_KEY", "mock-key")
    monkeypatch.setenv("APP_ORIGIN", origin)
    monkeypatch.setattr(assistant_ai, "provider", Server([["Xin chào."]]).connect)
    worst = assistant_ai.MAX_TURN_COST / 1e9
    args = Namespace(repeat=3, effort="low", max_usd=worst + 0.0001, out=tmp_path)
    rows = [row for row in questions() if row["id"] == "find-01"]
    results = run(rows, args, None)
    assert [result["run_cost_usd"] for result in results] == [0.00025]
    printed = capsys.readouterr().out
    assert "[1/3] find-01" in printed and "STOPPED" in printed

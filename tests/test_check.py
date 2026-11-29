import json
import shutil
from pathlib import Path

from triage import cli

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def run(labels, *extra):
    return cli.main(["check", "--labels", str(labels), *extra])


def test_the_gate_passes_on_the_golden_set_with_rules_only(capsys):
    assert run(SAMPLES / "labels.json") == 0
    out = capsys.readouterr().out
    assert "SCORE: 4/8 correct, 0 wrong, 4 left to a human, 0 errors (mode: rules)" in out
    assert "GATE: PASS" in out


def test_the_gate_fails_when_a_rule_gives_a_wrong_answer(tmp_path, capsys):
    shutil.copytree(SAMPLES, tmp_path / "s")
    labels = json.loads((tmp_path / "s" / "labels.json").read_text())
    for entry in labels:
        if entry["id"] == "synthetic-infra-curl":
            entry["label"] = "real_failure"  # the rule says infrastructure, so this is now a wrong answer
    (tmp_path / "s" / "labels.json").write_text(json.dumps(labels))
    assert run(tmp_path / "s" / "labels.json") == 1
    assert "GATE: FAIL" in capsys.readouterr().out


def test_the_gate_fails_when_too_few_are_correct(capsys):
    assert run(SAMPLES / "labels.json", "--min-correct", "5") == 1
    assert "GATE: FAIL" in capsys.readouterr().out


def test_an_unreachable_model_is_not_run_and_not_a_wrong_answer(monkeypatch, capsys):
    result = cli.evaluate(SAMPLES / "labels.json", mode="rules")
    decided = [row for row in result["rows"] if row["predicted"] == row["label"]]
    for row in decided[:2]:  # two answers the model would have given are lost to an error
        row["source"], row["predicted"] = "error", "needs_human_review"
    result["errors"], result["abstained"] = 2, result["abstained"] + 2
    monkeypatch.setattr(cli, "evaluate", lambda *a, **k: result)
    assert run(SAMPLES / "labels.json") == 2
    assert "GATE: NOT RUN" in capsys.readouterr().out

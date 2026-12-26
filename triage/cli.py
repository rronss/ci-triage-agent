from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path

from .diagnose import MODES, diagnose_run, diagnose_text, prepare
from .evaluate import evaluate, format_report
from .models import NEEDS_REVIEW, Diagnosis
from .redact import redact
from .slack import build_message, post


def load_known_flaky(path: str | None) -> tuple[str, ...]:
    if not path:
        return ()
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return tuple(line.strip() for line in lines if line.strip() and not line.startswith("#"))


def format_diagnosis(d: Diagnosis) -> str:
    lines = [f"Category:  {d.category}  (confidence: {d.confidence}, via {d.source})", f"Summary:   {d.summary}"]
    if d.evidence:
        lines.append("Evidence:")
        lines += [f"  - {e}" for e in d.evidence]
    lines.append(f"Next step: {d.next_step}")
    if d.redactions:
        lines.append(f"({d.redactions} secret-like values were redacted before analysis)")
    return "\n".join(lines)


def cmd_diagnose(args) -> int:
    known = load_known_flaky(args.known_flaky)
    if args.log_file:
        text = Path(args.log_file).read_text(encoding="utf-8", errors="replace")
        d = diagnose_text(text, mode=args.mode, known_flaky=known)
    elif args.repo and args.run_id:
        d, _ = diagnose_run(args.repo, args.run_id, mode=args.mode, known_flaky=known)
    else:
        print("error: give --log-file, or --repo and --run-id", file=sys.stderr)
        return 2
    print(json.dumps(d.to_dict(), indent=2) if args.json else format_diagnosis(d))
    return 0


def cmd_notify(args) -> int:
    webhook = os.environ.get("SLACK_WEBHOOK_URL")
    # Checked first so a misconfigured workflow fails loudly without spending a model call.
    if not webhook and not args.dry_run:
        print("error: SLACK_WEBHOOK_URL is not set, so there is nowhere to post the diagnosis. Add it as a "
              "repository secret, or use --dry-run to print the message instead.", file=sys.stderr)
        return 1

    known = load_known_flaky(args.known_flaky)
    run_url = f"https://github.com/{args.repo}/actions/runs/{args.run_id}"
    failed = False
    try:
        d, meta = diagnose_run(args.repo, args.run_id, mode=args.mode, known_flaky=known)
    except Exception as exc:
        # The triage itself broke (GitHub returned an error, the run has no failed job, no token, ...). The engineer
        # must still hear about it, so the traceback goes to the job log and a short notice goes to Slack in place
        # of a diagnosis. The command then exits non-zero, so the triage run shows as failed.
        traceback.print_exc()
        failed = True
        reason, _ = redact(f"{type(exc).__name__}: {exc}")
        meta = {"repository": args.repo}
        d = Diagnosis(
            category=NEEDS_REVIEW,
            confidence="low",
            summary=f"Triage could not complete ({reason[:300]}).",
            next_step="Triage this failure manually from the run logs.",
            source="error",
        )
    # Keep a record of the full diagnosis before posting, so it survives a Slack failure.
    record = json.dumps({"run_url": run_url, "meta": meta, "diagnosis": d.to_dict()}, indent=2)
    print(record)
    if args.out:
        Path(args.out).write_text(record + "\n", encoding="utf-8")

    payload = build_message(d, meta, run_url)
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        return 1 if failed else 0
    post(webhook, payload)
    print(f"Posted diagnosis for run {args.run_id} to Slack ({d.category}, {d.confidence})")
    return 1 if failed else 0


def cmd_download(args) -> int:
    from .github import GitHubClient

    _, log_text = GitHubClient().fetch_failure(args.repo, args.run_id)
    text, count = prepare(log_text)
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"Wrote {args.out} ({count} secret-like values redacted)")
    return 0


def cmd_build_dataset(args) -> int:
    from .dataset import build_dataset
    from .github import GitHubClient

    added = build_dataset(GitHubClient(), args.repo, Path(args.out), workflow=args.workflow)
    print(f"Added {len(added)} labelled runs to {args.out}/labels.json")
    return 0


def cmd_eval(args) -> int:
    result = evaluate(Path(args.labels), mode=args.mode, known_flaky=load_known_flaky(args.known_flaky))
    print(json.dumps(result, indent=2) if args.json else format_report(result))
    return 0


def cmd_check(args) -> int:
    """The quality gate: score the classifier on the golden set (the labelled samples) and fail if it is not good enough."""
    result = evaluate(Path(args.labels), mode=args.mode, known_flaky=load_known_flaky(args.known_flaky))
    total, abstained, errors = result["total"], result["abstained"], result["errors"]
    correct = sum(r["label"] == r["predicted"] for r in result["rows"])
    wrong = total - correct - abstained
    print(format_report(result))
    print()
    print(f"SCORE: {correct}/{total} correct, {wrong} wrong, {abstained} left to a human, {errors} errors (mode: {args.mode})")
    # A wrong answer is worse than "needs human review", so no wrong answer is allowed. Rules alone only decide what
    # they recognise, so the number that must be right is set per mode. If the model could not be reached, the score
    # says nothing about quality: that is exit code 2, "not run", and not a failure of the golden set.
    if wrong:
        print(f"GATE: FAIL ({wrong} wrong answer(s); none are allowed)")
        return 1
    if errors:
        print(f"GATE: NOT RUN ({errors} model call(s) failed, so the model could not be scored; check the API key and account)")
        return 2
    passed = correct >= args.min_correct
    print(f"GATE: {'PASS' if passed else 'FAIL'} (needs 0 wrong, 0 errors and at least {args.min_correct} correct)")
    return 0 if passed else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="triage", description="Diagnose failed GitHub Actions runs.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("diagnose", help="Diagnose one failed run (from GitHub) or a saved log file.")
    p.add_argument("--repo", help="owner/name")
    p.add_argument("--run-id", type=int)
    p.add_argument("--log-file")
    p.add_argument("--mode", choices=MODES, default="hybrid")
    p.add_argument("--known-flaky", help="File with one known-flaky test id (or substring) per line.")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_diagnose)

    p = sub.add_parser("notify", help="Diagnose a failed run and post the result to Slack (SLACK_WEBHOOK_URL).")
    p.add_argument("--repo", required=True)
    p.add_argument("--run-id", type=int, required=True)
    p.add_argument("--mode", choices=MODES, default="hybrid")
    p.add_argument("--known-flaky")
    p.add_argument("--dry-run", action="store_true", help="Print the Slack payload instead of posting it.")
    p.add_argument("--out", help="Also write the diagnosis record (JSON) to this file.")
    p.set_defaults(func=cmd_notify)

    p = sub.add_parser("download", help="Save the redacted log of a failed run to a file.")
    p.add_argument("--repo", required=True)
    p.add_argument("--run-id", type=int, required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_download)

    p = sub.add_parser("build-dataset", help="Download and auto-label the demo repo's failed runs.")
    p.add_argument("--repo", required=True)
    p.add_argument("--out", default="samples")
    p.add_argument("--workflow", default="ci.yml")
    p.set_defaults(func=cmd_build_dataset)

    p = sub.add_parser("eval", help="Score the classifier against a labelled set.")
    p.add_argument("--labels", default="samples/labels.json")
    p.add_argument("--mode", choices=MODES, default="hybrid")
    p.add_argument("--known-flaky")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("check", help="Quality gate: score the golden set and fail if it is not good enough.")
    p.add_argument("--labels", default="samples/labels.json")
    p.add_argument("--mode", choices=MODES, default="rules")
    p.add_argument("--min-correct", type=int, default=4, help="Fewest correct answers allowed (default 4: what rules decide).")
    p.add_argument("--known-flaky")
    p.set_defaults(func=cmd_check)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)

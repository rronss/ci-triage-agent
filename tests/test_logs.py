import re

from triage.logs import clean, extract_excerpt


def test_clean_strips_timestamps_and_ansi():
    raw = "2026-09-14T08:12:31.0370000Z \x1b[31mFAILED\x1b[0m tests/a.py::t\n2026-09-14T08:12:32Z plain"
    assert clean(raw) == "FAILED tests/a.py::t\nplain"


def test_short_log_returned_whole():
    text = "line one\nline two"
    assert extract_excerpt(text) == text


def test_long_log_keeps_error_and_stays_within_budget():
    noise = [f"step {i}: doing routine work" for i in range(5000)]
    noise[2500] = "##[error]Something specific broke here"
    text = "\n".join(noise + ["Process completed with exit code 1."])
    excerpt = extract_excerpt(text, max_chars=3000)
    assert "Something specific broke here" in excerpt
    assert "Process completed with exit code 1." in excerpt
    assert "lines omitted" in excerpt
    assert len(excerpt) < 3500


def test_long_log_without_signals_keeps_the_tail():
    text = "\n".join(f"quiet line {i}" for i in range(4000))
    excerpt = extract_excerpt(text, max_chars=2000)
    assert "quiet line 3999" in excerpt
    assert "quiet line 5\n" not in excerpt


def omitted_lines(excerpt):
    return sum(int(count) for count in re.findall(r"\[\.\.\. (\d+) lines omitted \.\.\.\]", excerpt))


def test_error_block_bigger_than_the_budget_keeps_its_first_lines():
    quiet = [f"step {i}: doing routine work" for i in range(300)]
    block = ["##[error]first failure: the database refused the connection"]
    block += [f"##[error]repeat {i} of the same failure" for i in range(400)]
    lines = quiet + block + quiet
    excerpt = extract_excerpt("\n".join(lines), max_chars=3000)
    assert "first failure: the database refused the connection" in excerpt
    assert "repeat 399 of the same failure" not in excerpt  # the block was cut short, not kept whole
    assert excerpt.endswith("step 299: doing routine work")  # the tail is still there
    assert len(excerpt) < 3500
    # The markers account for every line that was left out.
    kept = [line for line in excerpt.split("\n") if "lines omitted" not in line]
    assert len(kept) + omitted_lines(excerpt) == len(lines)


def test_error_block_that_runs_to_the_end_keeps_its_first_line_and_the_tail():
    quiet = [f"step {i}: doing routine work" for i in range(300)]
    block = ["FAILED tests/test_first.py::test_first - the first failure"]
    block += [f"FAILED tests/test_more.py::test_{i} - a later failure" for i in range(400)]
    lines = quiet + block + ["Process completed with exit code 1."]
    excerpt = extract_excerpt("\n".join(lines), max_chars=3000)
    assert "FAILED tests/test_first.py::test_first - the first failure" in excerpt
    assert excerpt.endswith("Process completed with exit code 1.")
    assert len(excerpt) < 3500
    kept = [line for line in excerpt.split("\n") if "lines omitted" not in line]
    assert len(kept) + omitted_lines(excerpt) == len(lines)

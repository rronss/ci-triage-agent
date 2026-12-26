from triage.redact import redact


def test_github_token_redacted():
    text, n = redact("using ghp_" + "a" * 36 + " to clone")
    assert "ghp_" not in text and n == 1


def test_key_value_secret_keeps_key_hides_value():
    text, _ = redact("export DB_PASSWORD=hunter2 && run")
    assert "hunter2" not in text
    assert "DB_PASSWORD=[REDACTED]" in text


def test_already_masked_values_left_alone():
    text, n = redact("GITHUB_TOKEN: ***")
    assert text == "GITHUB_TOKEN: ***" and n == 0


def test_bearer_header_and_url_credentials():
    text, _ = redact("Authorization: Bearer abc.def.ghi\nclone https://user:pw123@example.com/repo.git")
    assert "abc.def.ghi" not in text and "pw123" not in text


def test_multiline_private_key_removed():
    key = "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\nabcdef\n-----END RSA PRIVATE KEY-----"
    text, _ = redact(f"before\n{key}\nafter")
    assert "MIIEow" not in text and "before" in text and "after" in text


def test_email_redacted_but_git_ssh_remote_kept():
    text, _ = redact("author dev@example.com, remote git@github.com:org/repo.git")
    assert "dev@example.com" not in text
    assert "git@github.com" in text


def test_diagnostic_text_untouched():
    line = "E   TimeoutError: delivery not acknowledged within 0.25s"
    assert redact(line) == (line, 0)


def test_json_style_secret_is_redacted():
    text, n = redact('{"user": "ci", "password": "hunter2", "api_key":"k-123"}')
    assert "hunter2" not in text and "k-123" not in text and n == 2
    assert '"user": "ci"' in text and '"password": [REDACTED]' in text
    escaped, _ = redact('payload={\\"user\\": \\"ci\\", \\"password\\": \\"hunter2\\"}')  # JSON inside a string
    assert "hunter2" not in escaped and "ci" in escaped


def test_temporary_aws_key_id_is_redacted():
    text, n = redact("assumed role with key ASIA" + "Q" * 16 + " and AKIA" + "Z" * 16)
    assert "ASIA" not in text and "AKIA" not in text and n == 2


def test_slack_webhook_url_is_redacted():
    text, n = redact("curl -X POST https://hooks.slack.com/services/T00000000/B00000000/abcdEFGH1234 -d '{}'")
    assert "T00000000" not in text and "abcdEFGH1234" not in text and n == 1
    assert text.startswith("curl -X POST [REDACTED_SLACK_WEBHOOK] -d")


def test_command_line_flag_secret_is_redacted():
    text, n = redact("mysql --user ci --password hunter2 --host db\ndeploy --api-token 'abc 123' --verbose")
    assert "hunter2" not in text and "abc 123" not in text and n == 2
    assert "--user ci --password [REDACTED] --host db" in text and "--api-token [REDACTED] --verbose" in text


def test_a_flag_without_a_value_does_not_redact_the_next_flag_or_line():
    line = "docker login --password-stdin --username ci\nLogin Succeeded"
    assert redact(line) == (line, 0)

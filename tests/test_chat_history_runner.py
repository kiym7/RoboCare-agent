import subprocess


def test_node_chat_history_suite():
    result = subprocess.run(
        ["node", "--test", "tests/chat_history.test.js"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    assert result.returncode == 0, result.stdout + result.stderr

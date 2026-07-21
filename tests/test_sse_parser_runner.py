import subprocess


def test_node_sse_parser_suite():
    result = subprocess.run(
        [
            "node",
            "--test",
            "tests/sse_parser.test.js",
            "tests/stream_observer.test.js",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    assert result.returncode == 0, result.stdout + result.stderr

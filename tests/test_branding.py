from pathlib import Path


PRODUCTION_FILES = [
    Path("server.py"),
    Path("static/index.html"),
    Path("prompts/main_prompt.txt"),
    Path("prompts/report_prompt.txt"),
]


def test_production_brand_is_robot_care_desk():
    contents = {
        path: path.read_text(encoding="utf-8") for path in PRODUCTION_FILES
    }

    assert "扫地机器人智护台" in contents[Path("server.py")]
    assert "扫地机器人智护台" in contents[Path("static/index.html")]
    assert "扫地机器人智护台" in contents[Path("prompts/main_prompt.txt")]
    assert "扫地机器人智护台" in contents[Path("prompts/report_prompt.txt")]

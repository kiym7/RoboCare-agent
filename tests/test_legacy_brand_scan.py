from pathlib import Path


TEXT_SUFFIXES = {
    ".css",
    ".csv",
    ".html",
    ".js",
    ".json",
    ".log",
    ".md",
    ".py",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
LEGACY_NAMES = (
    "".join(("智", "扫", "通")),
    "".join(("黑", "马", "程", "序", "员")),
)
WORKSPACE_ROOT = Path(__file__).resolve().parents[1]


def test_workspace_contains_no_legacy_brand_text():
    matches = []
    for path in WORKSPACE_ROOT.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for legacy_name in LEGACY_NAMES:
            if legacy_name in content:
                matches.append(f"{path}: {legacy_name}")

    assert matches == []

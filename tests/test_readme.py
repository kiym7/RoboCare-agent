import hashlib
import re
from pathlib import Path


ROOT = Path(__file__).parents[1]
README_PATH = ROOT / "README.md"
README_BEFORE_GALLERY_SHA256 = (
    "94063f2a073cfecbab996a2e10760bdbb81695f57159579cdb48f93fc6408751"
)
GALLERY_PATHS = (
    "assets/demo4.png",
    "assets/demo3.png",
    "assets/demo1.png",
    "assets/demo2.png",
    "assets/demo5.png",
)
GALLERY_BLOCK = """## 功能展示

### 主页工作台与快捷入口

![主页工作台与快捷入口](assets/demo4.png)

### 独立新对话页面

![独立新对话页面](assets/demo3.png)

### 实时天气与连续对话

![实时天气与连续对话](assets/demo1.png)

### 模型与工具调用可观测性

![模型、工具、耗时与 Token 可观测性](assets/demo2.png)

### 历史会话检索与使用报告

![历史会话检索与使用报告](assets/demo5.png)

"""


def readme_text():
    return README_PATH.read_text(encoding="utf-8")


def test_readme_has_balanced_github_structure():
    text = readme_text()
    required = (
        "# 扫地机器人智护台",
        "## 核心亮点",
        "## 主要功能",
        "## 系统架构",
        "## 技术栈",
        "## 项目结构",
        "## 快速开始",
        "### 环境变量",
        "## API 接口",
        "## 会话记忆与 LLM 韧性",
        "## 测试",
        "## 常见问题",
        "## 安全与隐私",
        "## 后续规划",
    )
    assert all(heading in text for heading in required)
    assert "```mermaid" in text
    assert text.count("```") % 2 == 0

    assert GALLERY_BLOCK in text
    positions = [text.index(path) for path in GALLERY_PATHS]
    assert positions == sorted(positions)
    assert all((ROOT / path).is_file() for path in GALLERY_PATHS)
    assert text.index("## 主要功能") < text.index("## 功能展示")
    assert text.index("## 功能展示") < text.index("## 系统架构")

    without_gallery = text.replace(GALLERY_BLOCK, "", 1).removesuffix("\n")
    digest = hashlib.sha256(without_gallery.encode("utf-8")).hexdigest()
    assert digest == README_BEFORE_GALLERY_SHA256


def test_readme_uses_only_existing_local_links():
    text = readme_text()
    targets = re.findall(r"\[[^]]+\]\((?!https?://)([^)#]+)", text)
    assert targets
    assert all((ROOT / target).exists() for target in targets)


def test_readme_does_not_expose_secrets_or_removed_brands():
    text = readme_text()
    removed_brands = ("黑马" + "程序员", "智" + "扫通")
    assert all(name not in text for name in removed_brands)
    assert not re.search(
        r"(?i)(api[_-]?key|token|secret)\s*[=:]\s*['\"]?[0-9a-f]{32}",
        text,
    )

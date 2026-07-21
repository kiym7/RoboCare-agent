# README Feature Gallery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 只向现有 `README.md` 插入 5 张功能展示图片，并证明其余内容保持不变。

**Architecture:** 在“主要功能”和“系统架构”之间插入一个纯 Markdown 功能展示区块。测试通过固定的图片顺序、文件存在性和“移除新增区块后 SHA-256 等于修改前 README”三层约束限制修改范围。

**Tech Stack:** GitHub Flavored Markdown、pytest、Python hashlib/pathlib。

**Repository note:** 当前 Git 元数据不可用，不执行或声称 commit、branch 或 PR 操作；使用基线哈希和自动化测试作为变更边界证明。

---

### Task 1: Insert and verify the README gallery

**Files:**
- Modify: `tests/test_readme.py`
- Modify: `README.md`
- Read: `assets/demo1.png`
- Read: `assets/demo2.png`
- Read: `assets/demo3.png`
- Read: `assets/demo4.png`
- Read: `assets/demo5.png`

- [ ] **Step 1: Add a failing gallery contract test**

Add these constants and test to `tests/test_readme.py`:

```python
import hashlib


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


def test_readme_gallery_uses_all_assets_in_order_without_other_changes():
    text = readme_text()
    assert GALLERY_BLOCK in text
    positions = [text.index(path) for path in GALLERY_PATHS]
    assert positions == sorted(positions)
    assert all((ROOT / path).is_file() for path in GALLERY_PATHS)
    assert text.index("## 主要功能") < text.index("## 功能展示")
    assert text.index("## 功能展示") < text.index("## 系统架构")

    without_gallery = text.replace(GALLERY_BLOCK, "", 1).removesuffix("\n")
    digest = hashlib.sha256(without_gallery.encode("utf-8")).hexdigest()
    assert digest == README_BEFORE_GALLERY_SHA256
```

- [ ] **Step 2: Run the gallery contract and verify RED**

Run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider tests/test_readme.py -k gallery
```

Expected: FAIL because `README.md` does not contain `GALLERY_BLOCK`.

- [ ] **Step 3: Insert the exact gallery block**

In `README.md`, insert the exact `GALLERY_BLOCK` from Step 1 immediately before the existing `## 系统架构` heading. Do not modify the table above it or the architecture heading below it.

- [ ] **Step 4: Run README tests and verify GREEN**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_readme.py
```

Expected: all README tests PASS, including the baseline hash assertion.

- [ ] **Step 5: Run full regression and Markdown checks**

Run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider
node --test tests/chat_history.test.js tests/sse_parser.test.js tests/stream_observer.test.js
```

Also verify all five image paths exist, each appears once, Markdown code fences remain balanced, and the README contains no hard-coded 32-character secret. Expected: zero failures and no changes required outside `README.md` and `tests/test_readme.py`.

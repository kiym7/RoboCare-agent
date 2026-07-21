# 代码库品牌与废弃内容清理 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 删除旧品牌文字、废弃实现、过期文档和生成物，同时保持扫地机器人智护台当前功能完整。

**Architecture:** 用全项目文本扫描测试锁定品牌清理要求；源码删除仅限已由新架构替代且无生产引用的函数/配置；生成目录在验证绝对路径位于工作区后统一删除。

**Tech Stack:** Python、pytest、Node test runner、PowerShell 文件系统清理。

---

### Task 1: 旧品牌扫描保护

- Create: `tests/test_legacy_brand_scan.py`
- Modify: `tests/test_branding.py`
- Modify: `tests/test_frontend.py`

- [ ] 用拆分字符构造两个旧名称，扫描全部文本后缀。
- [ ] 运行测试确认旧视觉稿、旧计划和旧断言导致失败。
- [ ] 删除现有测试中的完整旧名称字面量，保留当前品牌正向断言。

### Task 2: 删除废弃源码与配置

- Modify: `agent/tools/agent_tools.py`
- Delete: `tests/test_demo_tools.py`
- Create: `tests/test_external_data.py`
- Modify: `utils/file_handler.py`
- Modify: `config/chroma.yml`
- Modify: `utils/config_handler.py`
- Modify: `utils/logger_handler.py`
- Modify: `utils/path_tool.py`
- Modify: `utils/prompt_loader.py`
- Modify: `rag/rag_service.py`
- Modify: `model/factory.py`

- [ ] 删除三个旧演示上下文函数和对应测试，只保留 CSV 引号/换行解析测试。
- [ ] 删除 MD5 函数、导入和配置。
- [ ] 删除纯打印/示例用途的 `__main__` 块，保留服务入口与向量入库入口。
- [ ] 整理 RAG 服务格式和模型工厂无效 Optional 类型。
- [ ] 运行相关单元测试。

### Task 3: 删除无关文件与目录

- Delete: `.superpowers/`
- Delete: `.idea/`
- Delete: `.pytest_cache/`
- Delete: all `__pycache__/` and `.pyc`
- Delete: `logs/`
- Delete: `md5.text`
- Delete: `docs/superpowers/plans/2026-07-21-qingyou-local-chat-implementation.md`
- Delete: `docs/superpowers/specs/2026-07-21-qingyou-local-chat-design.md`

- [ ] 解析并核对每个递归删除目标都位于 `D:\agent_project\agent01` 内。
- [ ] 删除列出的生成目录、日志和过期文档。
- [ ] 重新运行品牌扫描，预期无命中。

### Task 4: 完整验证和启动

- [ ] 运行 `python -m pytest -q`。
- [ ] 运行 Node 历史/SSE 测试。
- [ ] 运行 Python AST 和前端 JavaScript 语法检查。
- [ ] 验证 `API.txt`、`chroma_db/`、`data/` 仍存在且未修改。
- [ ] 启动 8502，验证健康接口、页面和静态资源。

---
name: principle
description: 识别并整理当前项目内的 Agent 规则入口，按入口 → principle.md → rules → docs 梳理链接、依赖和读取顺序。仅在用户手动 /principle 时触发。
disable-model-invocation: true
---

# 规则整理

## 常见规则入口

扫描项目根目录及自有子目录，识别已有项目规则，不处理全局的用户规则，项目包括但不限于：

- Codex：`AGENTS.md`、`AGENTS.override.md`。
- Claude Code：`CLAUDE.md`、`.claude/CLAUDE.md`、`.claude/rules/**/*.md`。
- Cursor：`AGENTS.md`、`.cursor/rules/**/*.mdc`。
- Gemini CLI：`GEMINI.md`。

## 文件分工

- 全局规则入口：保留原规则全局入口约定内容，按照`references/sheets.md`迁移；不改变局部的override规则
- `.agents/rules/principle.md`：维护通用原则、规则索引和读取条件。
- `.agents/rules/` 下其他文件：保存共享专项规则、声明 workflow 入口与触发条件。
- `.agents/workflows/`：保存渐进式披露的、按需读取的 workflow、示例和检查清单，不承载仅存在于此的全局强制规则。可被规则引用，或者直接使用

## 执行流程

1. 先读取并遵循当前任务适用的入口，再检查已识别规则、workflows 及相关引用。
2. 区分原生自动加载、必读依赖、条件读取和普通参考，检查断链、循环读取依赖、重复正文及无入口文档。
3. 在 principle.md 中整理规则索引按表格列出，注明文件链接、适用范围、读取条件和前置依赖。
4. 在对应规则中整理 workflow 入口与触发条件，具体步骤留在 workflows。
5. 以最小改动修复明确的问题，验证链接、依赖及作用域；无法确定的问题仅报告。

## 渐进式读取原则

- 共享链路：全局入口 → principle → 全局必读规则 → 按需使用专项规则 → 当前专项需要的 workflow。
- 有依赖时先读前置文档，无依赖时不强加顺序。
- workflow 按条件读取；普通参考链接不构成必读依赖，不递归加载全部文档。

## 修改边界

- 读取顺序不等于冲突优先级；保留原生加载、覆盖关系、作用域及 frontmatter。
- 保留原生导入语法，不把普通 Markdown 链接视为自动导入。
- 除了全局入口需要迁移外，其他文档不擅自新增要求、改变规则含义，或删除、合并、搬迁文件；规则冲突仅报告。如需修改则明确说明
- Markdown 链接相对于所在文件，原生导入按客户端约定解析。
- 保留用户及其他 agent 的已有改动；发现并发修改时停止修改受影响文件。

## 输出

简要说明识别到的入口、修改的文件、最终读取链路和待确认问题；无需调整则不修改。

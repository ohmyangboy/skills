# Skills

面向个人开发者的可组合 Agent Skills。自然对话优先，按需探索、定义草案和沉淀功能知识；不要求执行固定流水线。

## 安装

```bash
npx skills add ohmyangboy/skills
```

按需安装单个 Skill，例如：

```bash
npx skills add ohmyangboy/skills --skill spec
```

## 核心开发 Skills

| Skill | 说明 | 触发 |
| --- | --- | --- |
| [principle](./principle/SKILL.md) | 整理项目规则入口、专项规则、Workflows 和读取链路 | `/principle` |
| [seek](./seek/SKILL.md) | 探索想法、技术调研、需求讨论、可行性分析与隔离实验 | `/seek <问题或想法>` |
| [spec](./spec/SKILL.md) | 单文档功能草案、实施生命周期与项目规则注册、持续同步 | `/spec <功能或已有 Spec>` |
| [feat](./feat/SKILL.md) | 稳定功能知识沉淀、已有 Feature 维护、完成事件自动收口 | `/feat <功能>` 或项目规则注册后的完成确认 |

## 其他 Skills

| Skill | 说明 | 触发 |
| --- | --- | --- |
| [easein](./easein/SKILL.md) | 用 8 岁小孩能懂的方式解释一个概念或本次对话的行为，文字简短并配 Markdown / ASCII 图表 | `/easein <问题>` |
| [1leaf](./1leaf/SKILL.md) | 以「oi一页风」的个人开发者口吻撰写或改写小红书笔记 | 工具首发、开发周记、版本更新或真实里程碑分享 |

## 附录：怎么使用这些 Skills

```mermaid
flowchart LR
    P["principle · 整理项目规则"]
    Q["seek · 探索想法"]
    S["spec · 功能草案"]
    D["自然开发"]
    F["feat · 功能沉淀"]

    P -.->|"项目约束"| D
    Q -->|"可选"| S
    S --> D
    D -->|"确认完成"| F
```

- **小改动、Bug 修复**：直接对话开发，完成时检查并按需更新已有 Feature。
- **新功能、大功能、重构**：按需使用 `/seek` 探索，再用 `/spec` 定义草案并推进开发。
- **功能完成**：使用 `/feat` 沉淀知识；项目规则注册后，明确告知 Agent 功能完成即可触发收口，沉淀后移除对应 Spec。
- **项目规则整理**：按需调用 `/principle`。

Skills 可独立使用、自由组合，不必走完整流程。首次手动调用 `/spec` 或 `/feat` 会检查并注册各自的生命周期规则，后续同步与收口由项目 Rules 驱动。

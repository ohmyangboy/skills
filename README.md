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

## 附录：核心开发工作流

**Seek 探索可能性，Spec 定义意图，Feat 沉淀实际实现，Principle 整理项目约束。** 四者独立使用、自由组合，小改动不必创建 Spec。

### 1. 开发与功能收口

```mermaid
flowchart TD
    U["自然对话 / 开发需求"]
    Q["Seek · 可选探索"]
    S["Spec · 单文档草案"]
    D["自然开发 · 编码 / 调试 / 验证"]
    C{"用户明确确认功能完成？"}
    A{"存在关联 Spec？"}
    K{"实施范围、知识转移与删除条件满足？"}
    F["Feat · 创建或原地更新 Feature"]
    R["移除已收口 Spec · 不归档"]
    M["检查并按需更新已有 Feature"]
    B["保留 Spec · 说明阻塞"]
    E["结束本轮开发"]

    U -->|"小改动 / 已有功能迭代"| D
    U -->|"需要进一步探索"| Q
    U -->|"明确的复杂功能或重构"| S
    Q -->|"形成共识"| S
    Q -->|"直接实施"| D
    Q -->|"搁置或结束探索"| E
    S -->|"获得实施授权"| D
    D -->|"出现新想法或技术不确定性"| Q
    D -->|"相关需求 / 进度 / 验证变化"| S
    D --> C
    C -->|"尚未确认"| E
    C -->|"确认完成"| A
    A -->|"有"| K
    A -->|"无"| M
    K -->|"满足"| F
    K -->|"不满足"| B
    F --> R --> E
    M --> E
    B --> E
```

- 开发期间可以穿插 Seek、Bug 修复与新想法；无关修改不污染当前 Spec。
- 用户明确确认关联 Spec 的功能完成，或手动要求 Feat 收口时，核对实际实现及验证边界，先沉淀知识，再移除 Spec。
- 没有关联 Spec 时，日常开发按需维护已有 Feature；用户确认修复或更新完成时再次检查。普通开发不自动新建 Feature，无有效知识变化则不修改。
- 实施完成不等于完整验收或发布；收口条件不满足时保留 Spec。

### 2. 项目 Rules 与持续同步

```mermaid
flowchart TD
    P["Principle · 按需整理"]
    I["项目规则入口 · AGENTS.md 等"]
    G["项目通用原则 / 规则索引"]
    W["适用的专项 Rules / Workflows"]
    S["首次手动调用 Spec"]
    F["首次手动调用 Feat"]
    J["注册 / 复用 / 修复生命周期规则"]
    V["核对实际读取链路并报告注册状态"]
    N["后续自然对话开发"]
    C["事件驱动同步 · 每轮 Checkpoint"]
    D["Spec / Feature 文档"]
    E["用户完成确认 · Completion Event"]

    P -.->|"整理读取链路"| I
    I --> G --> W
    S --> J
    F --> J
    J -->|"最小必要项目级注册"| W
    J --> V
    W -->|"约束后续开发"| N
    N --> C --> D
    N --> E
    E -->|"收口或检查"| D
```

图中的规则层级为示意：单入口项目可以直接注册到现有规则文件，不强制创建 `.agents/`。首次手动调用 `/spec` 或 `/feat` 时检查并注册各自的持续维护规则，报告注册状态（registered / reused / repaired / unregistered）。已注册的规则负责后续自然语言开发中的同步及完成事件，无须重复调用 Skill。

注册是提示层行为约束，不是后台监听或程序级 Hook；自动执行仍依赖 Agent 遵循实际生效的项目规则。

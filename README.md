# skills

一组用于 OpenCode 的自定义 skill 集合。

## 什么是 skill

Skill 是一段可复用的指令，用来告诉 AI 在特定任务下该怎么做。
每个 skill 放在独立目录中，核心文件是 `SKILL.md`。

## 目录结构

```
skills/
└── easein/
    └── SKILL.md
```

## 已有 skill

### easein

把复杂的概念或本次对话中的行为，用像对 8 岁小孩说话的方式解释清楚，
并尽量用简短文字和简单的 Markdown / ASCII 图表呈现。

触发方式：

```
/easein <你想问的概念>
```

## 使用

1. 将 skill 目录放到 OpenCode 能识别的 skills 路径下。
2. 在对话中输入 `/easein` 加问题即可触发。

## 许可证

见 [LICENSE](./LICENSE)。

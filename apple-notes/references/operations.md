# 操作接口

入口是本 skill 的 `scripts/notes.py`，基础操作依赖 Python 标准库、macOS `osascript` 与已授权的 Notes 自动化接口。每次请求一个 UTF-8 JSON 对象，无 Shell 内容拼接。

```bash
APPLE_NOTES_SKILL_DIR="/Users/yangbukun/Desktop/code/skills/apple-notes"
python3 "$APPLE_NOTES_SKILL_DIR/scripts/notes.py" /absolute/path/request.json --output /absolute/path/result.json
```

路径以实际 `SKILL.md` 父目录为准。`--output` 保存完整响应（权限 0600），终端只显示摘要；没有该参数时只读动作输出完整响应。已有笔记写入加 `--snapshot /absolute/path/before.json`，内容必须是此前完整成功的 `get` 响应。

## 读取

```json
{"action":"accounts"}
```

```json
{"action":"folders","accountId":"ACCOUNT_ID"}
```

```json
{"action":"list","accountId":"ACCOUNT_ID","query":"关键词","limit":50}
```

`list` 默认仅按标题搜索，返回元数据，不读取正文和附件；`folderId` 限定目录，`searchBody: true` 才搜可读正文。`limit` 为 1–500，`truncated` 表示结果不完整。用户要求查看回收区时才用 `includeDeleted: true`。

```json
{"action":"get","accountId":"ACCOUNT_ID","id":"NOTE_ID"}
```

包含标题、账户、目录、修改时间、锁定/共享状态，以及可读正文的 HTML/纯文本和附件信息。锁定项只有元数据。`selection` 读当前选中项，不是编辑状态检测；`show` 接受账户与笔记 ID，会激活 App，仅用于用户明确要求打开或已授权的前台编辑/排版；普通写入不调用。

## 创建与编辑

```json
{"action":"create","accountId":"ACCOUNT_ID","folderId":"FOLDER_ID","title":"📅 行事历","text":"第一段正文。\n第二段正文。"}
```

创建自动插入标题首段；正文已以同一标题开头时合并，避免重复。省略目录使用该账户默认目录；同目录同标题拒绝重复创建。复杂排版使用 [段落数组](formatting.md)。

输入 `text`、`textFile`、`blocks`、`html`、`htmlFile`、`markdown`、`markdownFile` 七选一。文本不做 Markdown 解释。HTML 只接受简单语义标签及链接，拒绝字体、字号、样式、`font/span` 和原生附件结构；不要粘回 `get.html` 的导出样式。更新需要完整正文，包括标题。

```json
{"action":"update","accountId":"ACCOUNT_ID","id":"NOTE_ID","blocks":[{"type":"title","text":"📅 行事历"},{"type":"body","text":"更新后的正文。"}]}
```

更新、移动、插附件都需要快照。脚本对正文替换保守保护复杂内容；不能安全后台修改时报告该项受限，获准前台操作后才用原生编辑器局部修改。`allowSelected: true` 只用于已明确停止编辑的目标；新建笔记也默认后台完成，不因新建而自动获得前台排版权限。备份与日志在 `~/Documents/Apple Notes/YYYY-MM-DD/operations/<operation>/`。

`create/update` 可指定 `formatMode: background`（默认）或 `native`。默认返回 `formatVerification: not-checked`，内容回读通过即可完成；不需继续 UI 排版。`native` 返回 `needs-native-formatting`，只在已授权的前台流程中使用。两种模式都会返回可选 `nativeFormatPlan`，**不是已验证结果，也不是自动操作 UI 的指令**。原生操作完成后才使用：

```json
{"action":"verifyFormat","accountId":"ACCOUNT_ID","id":"NOTE_ID","nativeFormatPlan":[{"type":"title","text":"📅 行事历"},{"type":"body","text":"更新后的正文。"}]}
```

读回核对段落内容与原生标签；`formatVerification: verified` 才代表通过格式检查。此动作只读。

## 目录与附件

```json
{"action":"ensureFolder","accountId":"ACCOUNT_ID","path":["项目","项目名"]}
```

```json
{"action":"move","accountId":"ACCOUNT_ID","id":"NOTE_ID","targetFolderId":"FOLDER_ID"}
```

```json
{"action":"attach","accountId":"ACCOUNT_ID","id":"NOTE_ID","file":"/absolute/path/document.pdf"}
```

```json
{"action":"exportAttachment","accountId":"ACCOUNT_ID","id":"NOTE_ID","attachmentId":"ATTACHMENT_ID","file":"/absolute/path/new-export.pdf"}
```

目录按父容器/ID 定位，移动限定同账户。导出目标不能已存在。插入成功且导出哈希匹配才标记 `verification: verified`；解析器漏列时返回 `needs-native-verification`。不为文件单建笔记。

超时、未知结果或核验失败后先读回状态和日志；不自动重试创建、更新、移动或插文件。不提供删除、解锁、共享或强制覆盖命令；只读私有存储用于保护/核验，不直接修改数据库。

## Markdown 中转

后台一次性覆盖同一篇笔记正文，保留 ID 和目录；不打开窗口。Markdown 路径需要 `scripts/requirements.txt` 中的 markdown-it-py 和 beautifulsoup4，缺失时报明依赖，不自动修改全局环境。

1. `get` 保存最新完整快照，核对选中状态和附件；复杂内容继续受保护。
2. 只读导出：`python3 scripts/markdown_bridge.py before.json --output draft.md`。输出不能覆盖已有文件。导出会去除字体样式，并比较往返文字、链接、列表层级；不一致即停止，不能删除复杂节点后绕过检查。
3. 编辑 Markdown 的标题、分节、留白和列表。排版任务必须核对原文与新稿可见文字一致，保持链接和列表层级。首段为唯一的 `# 完整笔记标题`；分节用 `##` / `###`。现有笔记标题也需保留。
4. 请求 `{"action":"update","accountId":"ACCOUNT_ID","id":"NOTE_ID","markdownFile":"/absolute/path/draft.md"}`，配合 `--snapshot before.json`。创建同样接受 `markdown` 或 `markdownFile`，另提供 `title`。
5. 写前检查并发变化、备份；写后核对文字、链接及列表层级。任何不一致报告未通过并保留备份，不自动重试。

Markdown 模式仅支持 `background`；`nativeFormatPlan` 为空，不触发前台排版。支持常规段落、标题、嵌套有序/无序列表、引用、代码、强调和链接；不承诺 Notes 原生标题、语法高亮或视觉一致。拒绝图片、原始 HTML、表格和核对清单；原笔记的附件与数据库附属内容检查仍保留。删除线等无法完整往返的样式停止导出。普通列表只在此路径放行，其他正文接口保持原保护。

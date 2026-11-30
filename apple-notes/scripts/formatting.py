"""Apple Notes paragraph payloads; HTML is a transport, not the native style API."""
from html import escape
from html.parser import HTMLParser

KINDS = {"title", "heading", "subheading", "body", "monospaced", "bullet", "dashed", "numbered", "quote", "blank"}
SHORTCUTS = {"title": "super+shift+t", "heading": "super+shift+h", "subheading": "super+shift+j",
             "body": "super+shift+b", "monospaced": "super+shift+m", "bullet": "super+shift+7",
             "dashed": "super+shift+8", "numbered": "super+shift+9", "quote": "super+apostrophe"}


class FormatError(ValueError):
    pass


class SemanticHTML(HTMLParser):
    """Accept simple semantic HTML, preserving inline emphasis and links."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.stack, self.parts, self.text = [], [], [], []
        self.bold, self.list_kinds = [], []
        self.kind = "body"

    def flush(self):
        text = "".join(self.text).rstrip("\n")
        if self.parts or text:
            self.blocks.append({"type": self.kind if text else "blank", "text": text, "_inline": "".join(self.parts), "boldRanges": self.bold})
        self.parts, self.text, self.kind = [], [], "body"
        self.bold = []

    def handle_starttag(self, tag, attrs):
        allowed = {"div", "p", "h1", "h2", "h3", "br", "b", "strong", "i", "em", "u", "s", "a", "tt", "code", "pre", "blockquote", "ul", "ol", "li"}
        permitted = {"a": {"href"}, "ul": {"class"}, "ol": {"start"}, "li": {"value"}}
        if tag not in allowed or any(key not in permitted.get(tag, set()) for key, _ in attrs):
            raise FormatError("只接受语义 HTML；字体、字号、style、font/span 或复杂内容请改用 text/blocks 和原生格式。")
        if tag == "ul" and dict(attrs).get("class", "") not in {"", "Apple-dash-list"}:
            raise FormatError("只接受 Notes 的原生短划线列表类，不接受自定义样式。")
        if tag in {"ul", "ol"}:
            self.list_kinds.append("numbered" if tag == "ol" else "dashed" if dict(attrs).get("class") == "Apple-dash-list" else "bullet")
        if tag in {"div", "p", "pre", "blockquote", "li"}:
            self.flush()
            self.kind = {"pre": "monospaced", "blockquote": "quote", "li": self.list_kinds[-1] if self.list_kinds else "bullet"}.get(tag,
                self.list_kinds[-1] if "li" in self.stack else "quote" if "blockquote" in self.stack else "monospaced" if "pre" in self.stack else "body")
        elif tag in {"h1", "h2", "h3"}:
            kind = {"h1": "title", "h2": "heading", "h3": "subheading"}[tag]
            if self.text and self.kind != kind:
                self.flush()
            self.kind = kind
        elif tag == "br":
            self.parts.append("<br>")
            self.text.append("\n")
            return
        elif tag in {"b", "strong", "i", "em", "u", "s", "a", "tt", "code"}:
            if tag == "tt" and self.kind == "body" and not self.text:
                self.kind = "monospaced"
            attribute = ""
            if tag == "a":
                href = dict(attrs).get("href", "")
                if not href.startswith(("https://", "http://", "applenotes:", "mailto:")):
                    raise FormatError("链接需要明确的 http(s)、applenotes 或 mailto 地址。")
                attribute = ' href="' + escape(href, quote=True) + '"'
            self.parts.append("<" + tag + attribute + ">")
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in {"b", "strong", "i", "em", "u", "s", "a", "tt", "code"}:
            self.parts.append("</" + tag + ">")
        if tag in self.stack:
            index = len(self.stack) - 1 - self.stack[::-1].index(tag)
            self.stack = self.stack[:index]
        if tag in {"ul", "ol"} and self.list_kinds:
            self.list_kinds.pop()
        if tag in {"div", "p", "pre", "blockquote", "li"} or (tag in {"h1", "h2", "h3"} and not any(t in self.stack for t in ("div", "p"))):
            self.flush()

    def handle_data(self, text):
        if not text.strip() and not self.parts and not any(t in self.stack for t in {"div", "p", "h1", "h2", "h3", "pre", "blockquote", "li"}):
            return
        start = len("".join(self.text))
        if any(tag in self.stack for tag in ("b", "strong")) and text:
            end = start + len(text)
            if self.bold and self.bold[-1][1] == start:
                self.bold[-1][1] = end
            else:
                self.bold.append([start, end])
        self.text.append(text)
        self.parts.append(escape(text))


def from_html(value):
    parser = SemanticHTML()
    parser.feed(value)
    parser.close()
    parser.flush()
    return parser.blocks


def from_text(value):
    return [{"type": "body" if line else "blank", "text": line} for line in value.split("\n")]


def document(action, title, blocks):
    if not isinstance(blocks, list) or not blocks:
        raise FormatError("blocks 必须是非空段落数组。")
    normalized = []
    for block in blocks:
        if not isinstance(block, dict) or block.get("type", "body") not in KINDS or not isinstance(block.get("text", ""), str):
            raise FormatError("段落需要有效的 type 和字符串 text。")
        kind, text = block.get("type", "body"), block.get("text", "")
        if "\n" in text and kind != "monospaced":
            raise FormatError("标题和列表项必须各占一段，不能在 text 中混入多个段落。")
        normalized.append({**block, "type": kind, "text": text})
    if action == "create":
        if not isinstance(title, str) or not title.strip() or "\n" in title:
            raise FormatError("创建需要一个完整的单行标题。")
        if normalized[0]["text"].strip() == title.strip():
            normalized[0] = {"type": "title", "text": title}
        else:
            normalized.insert(0, {"type": "title", "text": title})
    if any(b["type"] == "title" for b in normalized[1:]):
        raise FormatError("只有首段使用标题；分节使用 heading 或 subheading。")

    html, paragraphs = [], []
    for block in normalized:
        kind, text = block["type"], block["text"]
        # Cocoa's Notes HTML importer scales CSS sizes. This is only a readable
        # transport fallback, measured on this Mac; native styles are applied in UI.
        size = {"title": 33, "heading": 26}.get(kind, 20)
        weight = 700 if kind in {"title", "heading", "subheading"} else 400
        family = "monospace" if kind == "monospaced" else "-apple-system"
        style = f"font-family: {family}; font-size: {size}px; font-weight: {weight}"
        content = block.get("_inline", escape(text).replace("\n", "<br>")) or "<br>"
        tag = "pre" if kind == "monospaced" else "div"
        if kind == "monospaced":
            content = escape(text)
        html.append(f'<{tag} style="{style}">{content}</{tag}>')
        paragraphs.append({"type": kind, "text": text, "shortcut": SHORTCUTS.get(kind, SHORTCUTS["body"]),
                           "boldRanges": block.get("boldRanges", [])})
    return {"html": "\n".join(html), "nativeFormatPlan": paragraphs,
            "formatVerification": "needs-native-formatting"}


def verify_native(actual_html, plan):
    """Native Notes exports its actual paragraph styles as semantic tags."""
    try:
        actual = from_html(actual_html)
    except FormatError:
        return {"verified": False, "reason": "读回仍有自定义字体/字号，不能认定为原生段落格式。"}
    def comparable(p):
        value = {"type": p["type"], "text": p["text"]}
        if p["type"] not in {"title", "heading", "subheading"}:
            value["boldRanges"] = p.get("boldRanges", [])
        return value
    expected = [comparable(p) for p in plan]
    actual = [comparable(p) for p in actual]
    return {"verified": actual == expected, "expected": expected, "actual": actual}

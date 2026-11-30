#!/usr/bin/env python3
"""Scoped Apple Notes automation; JSON request in, JSON result out."""
import argparse
import datetime as dt
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import uuid
sys.dont_write_bytecode = True
from markdown_bridge import render_markdown, structure
from formatting import KINDS, FormatError, document, from_html, from_text, verify_native

ACTIONS = {"accounts", "folders", "list", "selection", "get", "show", "verifyFormat", "create",
           "ensureFolder", "update", "move", "attach", "exportAttachment"}
EXISTING_WRITES = {"update", "move", "attach"}
WRITES = EXISTING_WRITES | {"create", "ensureFolder", "exportAttachment"}
GUARD_FIELDS = ("id", "accountId", "modified", "folderId", "html")


class NotesError(Exception):
    def __init__(self, code, message, **details):
        self.payload = {"code": code, "message": message, **details}
        super().__init__(message)


def absolute(value):
    if not isinstance(value, str) or not value:
        raise NotesError("INVALID_PATH", "路径必须是非空字符串。")
    return Path(value).expanduser().resolve()


def read_json(path):
    try:
        value = json.loads(absolute(str(path)).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise NotesError("INVALID_JSON", "无法读取 JSON 文件。", detail=str(exc))
    if not isinstance(value, dict):
        raise NotesError("INVALID_JSON", "JSON 顶层必须是对象。")
    return value


def save_json(path, value):
    path = absolute(str(path))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        os.chmod(path, 0o600)
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def digest(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def plain_html(body):
    class Text(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.parts = []
        def handle_data(self, data):
            self.parts.append(data)
        def handle_starttag(self, tag, attrs):
            if tag in {"div", "p", "br", "li", "h1", "h2", "h3", "pre", "blockquote"}:
                self.parts.append(" ")
        def handle_endtag(self, tag):
            self.handle_starttag(tag, [])
    parser = Text()
    parser.feed(body)
    return " ".join("".join(parser.parts).split())


def unwrap(response):
    result = response.get("result")
    if response.get("ok") is not True or not isinstance(result, dict):
        raise NotesError("INVALID_RESPONSE", "需要完整的成功 get 响应，不能使用终端摘要。")
    return result


def bridge(request, timeout):
    with tempfile.TemporaryDirectory(prefix="apple-notes-request-") as temp:
        request_path = Path(temp) / "request.json"
        save_json(request_path, request)
        command = ["osascript", "-l", "JavaScript",
                   str(Path(__file__).resolve().with_name("bridge.js")), str(request_path)]
        try:
            run = subprocess.run(command, capture_output=True, text=True,
                                 timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            raise NotesError("TIMEOUT", "脚本超时；写入结果可能未知，请先回读核对，不要重试写入。",
                             outcomeUnknown=request["action"] in WRITES)
        except OSError as exc:
            raise NotesError("BRIDGE_UNAVAILABLE", "无法启动 osascript。", detail=str(exc))
        try:
            response = json.loads(run.stdout)
        except ValueError:
            raise NotesError("BRIDGE_FAILED", "脚本未返回有效 JSON。",
                             detail=run.stderr.strip()[:1000], exitCode=run.returncode,
                             outcomeUnknown=request["action"] in WRITES)
        if not isinstance(response, dict) or response.get("ok") is not True:
            error = response.get("error", {}) if isinstance(response, dict) else {}
            if not isinstance(error, dict):
                error = {"message": str(error)}
            if request["action"] in WRITES:
                error.setdefault("outcomeUnknown", True)
            raise NotesError(error.pop("code", "BRIDGE_FAILED"),
                             error.pop("message", "备忘录操作失败。"), **error)
        if run.returncode:
            raise NotesError("BRIDGE_FAILED", "脚本退出异常，请先回读核对。",
                             exitCode=run.returncode, outcomeUnknown=request["action"] in WRITES)
        return response


def prepare(request):
    request = dict(request)
    request.pop("markdownRendered", None)  # Derived only from successful Markdown parsing.
    action = request.get("action")
    if action not in ACTIONS:
        raise NotesError("INVALID_ACTION", "必须指定一个受支持的 action。")
    files = [key for key in ("htmlFile", "textFile", "markdownFile") if key in request]
    inputs = files + [key for key in ("html", "text", "blocks", "markdown") if key in request]
    if len(inputs) > 1:
        raise NotesError("CONTENT_CONFLICT", "text、textFile、blocks、html、htmlFile、markdown、markdownFile 只能提供一个。")
    if files:
        if action not in {"create", "update"}:
            raise NotesError("INVALID_CONTENT", "正文文件仅用于 create 或 update。")
        key = files[0]
        path = absolute(request.pop(key))
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise NotesError("CONTENT_UNREADABLE", "无法读取正文文件。", detail=str(exc))
        request[{"htmlFile": "html", "textFile": "text", "markdownFile": "markdown"}[key]] = content
    if action in {"create", "update"}:
        mode = request.get("formatMode", "background")
        if mode not in ("background", "native"):
            raise NotesError("INVALID_FORMAT_MODE", "formatMode 仅支持 background 或 native。")
        request["formatMode"] = mode
        try:
            if "markdown" in request:
                if mode != "background":
                    raise FormatError("Markdown 中转仅支持 background 模式。")
                request.update(render_markdown(request.pop("markdown"), action, request.get("title")))
                request["markdownRendered"] = True
                blocks = None
            elif "blocks" in request:
                blocks = request.pop("blocks")
                if not isinstance(blocks, list) or any(not isinstance(b, dict) or set(b) - {"type", "text"} for b in blocks):
                    raise FormatError("blocks 只接受段落 type/text；内联强调和链接可用语义 HTML。")
            elif isinstance(request.get("text"), str):
                blocks = from_text(request.pop("text"))
            elif isinstance(request.get("html"), str):
                blocks = from_html(request.pop("html"))
            else:
                raise FormatError("创建或更新需要 text、textFile、blocks 或语义 HTML。")
            if blocks is not None:
                request.update(document(action, request.get("title"), blocks))
            if mode == "background":
                request["formatVerification"] = "not-checked"
            request["canPastePlaintext"] = bool(inputs and inputs[0] in {"text", "textFile", "blocks"})
            if request["canPastePlaintext"]:
                request["nativePlaintext"] = "\n".join(p["text"] for p in request["nativeFormatPlan"])
        except FormatError as exc:
            raise NotesError("INVALID_FORMAT", str(exc))
    if "destinationFile" in request:
        if "file" in request:
            raise NotesError("PATH_CONFLICT", "file 与 destinationFile 只能提供一个。")
        request["file"] = request.pop("destinationFile")
    if "file" in request:
        request["file"] = str(absolute(request["file"]))
    if action in {"attach", "exportAttachment"}:
        if "file" not in request:
            raise NotesError("MISSING_FILE", "需要 file 的绝对路径。")
        file = Path(request["file"])
        if action == "attach" and not file.is_file():
            raise NotesError("MISSING_FILE", "附件源文件不存在。")
        if action == "exportAttachment":
            if file.exists() or file.is_symlink():
                raise NotesError("EXPORT_EXISTS", "导出目标已存在，拒绝覆盖。")
            if not file.parent.is_dir():
                raise NotesError("EXPORT_DIRECTORY", "导出目标目录不存在。")
    return request


def refuse_complex_update(note, allow_lists=False):
    if note.get("attachmentsUnavailable") or note.get("attachments"):
        raise NotesError("COMPLEX_NOTE", "附件信息不可用或笔记含附件；请用原生编辑器局部修改，保留原笔记结构。")
    if re.search(r"<\s*(img|object|table|input|audio|video|canvas|svg|embed)\b|checklist|Apple-dash-list", note["html"], re.I):
        raise NotesError("COMPLEX_NOTE", "笔记含列表、清单、图片、表格或其他复杂内容；请用原生编辑器局部修改。")
    if not allow_lists and re.search(r"<\s*(ul|ol|li)\b", note["html"], re.I):
        raise NotesError("COMPLEX_NOTE", "普通列表请使用 Markdown 中转并核对结构。")
    match = re.search(r"/ICNote/p(\d+)$", note["id"])
    if not match:
        raise NotesError("UNSUPPORTED_UPDATE", "无法可靠核对该账户的附件；请用原生编辑器局部修改。")
    database = Path.home() / "Library/Group Containers/group.com.apple.notes/NoteStore.sqlite"
    try:
        with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=2) as db:
            pk = int(match.group(1))
            row = db.execute("SELECT ZIDENTIFIER FROM ZICCLOUDSYNCINGOBJECT WHERE Z_PK=?", (pk,)).fetchone()
            if not row or not row[0]:
                raise sqlite3.DatabaseError("note identity unavailable")
            count = db.execute("SELECT COUNT(*) FROM ZICCLOUDSYNCINGOBJECT WHERE ZNOTE=?", (pk,)).fetchone()[0]
            if count:
                raise NotesError("COMPLEX_NOTE", "本机记录显示笔记含附件或历史附属内容；请用原生编辑器局部修改。")
    except (sqlite3.Error, OSError, ValueError) as exc:
        raise NotesError("ATTACHMENT_CHECK_UNAVAILABLE", "无法只读核对附件，已停止整篇更新；请用原生编辑器局部修改。",
                         detail=str(exc))


def guard_existing(request, snapshot_path, timeout):
    if not snapshot_path:
        raise NotesError("SNAPSHOT_REQUIRED", "update、move、attach 必须提供 --snapshot 的完整 get 响应。")
    snapshot = unwrap(read_json(snapshot_path))
    if any(key not in snapshot for key in GUARD_FIELDS):
        raise NotesError("INCOMPLETE_SNAPSHOT", "快照缺少 id、accountId、modified、folderId 或 html。")
    if request.get("id") != snapshot["id"] or request.get("accountId") != snapshot["accountId"]:
        raise NotesError("SNAPSHOT_MISMATCH", "请求的笔记或账户与快照不一致。")
    live = unwrap(bridge({"action": "get", "id": request["id"],
                          "accountId": request["accountId"]}, timeout))
    for key in GUARD_FIELDS:
        if key not in live or live[key] != snapshot[key]:
            raise NotesError("CONCURRENT_CHANGE", "笔记已变化，已停止写入；请重新读取并确认目标内容。", field=key)
    if not isinstance(live["html"], str) or digest(live["html"]) != digest(snapshot["html"]):
        raise NotesError("SNAPSHOT_MISMATCH", "正文快照无效或已变化。")
    if live.get("locked") or live.get("shared") or live.get("deleted"):
        raise NotesError("PROTECTED_NOTE", "不修改锁定、共享或最近删除中的笔记。")
    if request["action"] == "update":
        refuse_complex_update(live, allow_lists=request.get("markdownRendered") is True)
    if request["action"] == "update" and request.get("markdownRendered") and structure(live["html"])["links"] != structure(request["html"])["links"]:
        raise NotesError("LINKS_CHANGED", "Markdown 更新必须保留原链接及顺序。")
    return live


def verify(request, response, before, timeout):
    after = unwrap(bridge({"action": "get", "id": request["id"],
                           "accountId": request["accountId"]}, timeout))
    written = unwrap(response)
    if after.get("id") != request["id"] or after.get("accountId") != request["accountId"]:
        raise NotesError("READBACK_MISMATCH", "回读的笔记身份不一致；不要重试写入。", outcomeUnknown=True)
    if request["action"] == "move":
        good = after.get("folderId") == request.get("targetFolderId") and after.get("html") == before["html"]
    elif request["action"] == "update":
        if request.get("markdownRendered") and structure(request["html"]) != structure(after.get("html", "")):
            raise NotesError("READBACK_STRUCTURE_MISMATCH", "写入后的链接或列表结构不一致，请审阅，勿重试。", outcomeUnknown=True)
        good = after.get("html") == written.get("html") and after.get("folderId") == before["folderId"]
        if good and plain_html(request["html"]) != " ".join(after.get("plaintext", "").split()):
            response.update(ok=False, verification="needs-review", readback=after,
                            error={"code": "READBACK_TEXT_MISMATCH", "message": "更新已提交，但正文文本核对不一致；请审阅，勿直接重试。"})
            return response
    else:
        old_ids = {a.get("id") for a in before.get("attachments", [])}
        submitted = written.get("submittedAttachment", {})
        additions = [a for a in after.get("attachments", []) if a.get("id") not in old_ids]
        good = any(a.get("id") == submitted.get("id") for a in additions) if submitted.get("id") else False
        response["verification"] = "needs-native-verification"
        if good:
            exported = Path(request["backupPath"]).parent / "attachment-export"
            try:
                bridge({"action": "exportAttachment", "id": request["id"],
                        "accountId": request["accountId"], "attachmentId": submitted["id"],
                        "file": str(exported)}, timeout)
                source_hash = hashlib.sha256(Path(request["file"]).read_bytes()).hexdigest()
                export_hash = hashlib.sha256(exported.read_bytes()).hexdigest()
                if source_hash == export_hash:
                    response.update(verification="verified", attachmentSha256=source_hash)
            except (NotesError, OSError):
                pass  # Submitted file still needs native byte verification; never retry insertion.
        response["readback"] = after
        return response
    if not good:
        raise NotesError("READBACK_MISMATCH", "操作后的状态未通过回读核对；不要重试写入。", outcomeUnknown=True)
    response.update(verification="verified", readback=after)
    return response


def compact(response):
    if response.get("ok") is not True:
        return response
    result = response.get("result", {})
    keys = ("id", "accountId", "title", "folderId", "folderPath", "modified", "locked", "shared", "deleted", "file", "name", "submittedAttachment")
    value = {"ok": True, "result": {k: result[k] for k in keys if k in result}} if isinstance(result, dict) else {"ok": True}
    for key in ("action", "verification", "formatMode", "formatVerification", "nativeFormatPlan", "canPastePlaintext", "nativePlaintext", "backupPath", "backupSha256", "logPath", "outputPath"):
        if key in response:
            value[key] = response[key]
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", help="单操作 JSON 请求文件")
    parser.add_argument("--snapshot", help="此前 get --output 保存的完整响应")
    parser.add_argument("--output", help="保存完整响应（权限 600）；终端只显示摘要")
    parser.add_argument("--timeout", type=float, default=120, help="每次脚本调用超时秒数（默认 120）")
    args = parser.parse_args()
    log = None
    response = None
    request = None
    try:
        if args.timeout <= 0:
            raise NotesError("INVALID_TIMEOUT", "timeout 必须大于零。")
        request = prepare(read_json(args.request))
        if args.output and request.get("action") == "exportAttachment" and absolute(args.output) == Path(request["file"]):
            raise NotesError("OUTPUT_CONFLICT", "JSON 输出路径不能与附件导出路径相同。")
        before = guard_existing(request, args.snapshot, args.timeout) if request["action"] in EXISTING_WRITES else None
        if request["action"] in WRITES:
            date = dt.datetime.now().strftime("%Y-%m-%d")
            unique = dt.datetime.now().strftime("%H%M%S") + "-" + uuid.uuid4().hex[:10]
            log = Path.home() / "Documents/Apple Notes" / date / "operations" / unique
            log.mkdir(parents=True, mode=0o700)
            if before is not None:
                backup = log / "before.json"
                save_json(backup, {"ok": True, "result": before, "htmlSha256": digest(before["html"])})
                request.update(expectedModified=before["modified"], expectedBody=before["html"],
                               expectedFolderId=before["folderId"], backupPath=str(backup))
            save_json(log / "request.json", request)
        if request["action"] == "verifyFormat":
            plan = request.get("nativeFormatPlan")
            if not isinstance(plan, list) or not plan or any(not isinstance(p, dict) or p.get("type") not in KINDS or not isinstance(p.get("text"), str) for p in plan):
                raise NotesError("INVALID_FORMAT_PLAN", "需要 create/update 返回的 nativeFormatPlan。")
            response = bridge({"action": "get", "accountId": request.get("accountId"), "id": request.get("id")}, args.timeout)
            checked = verify_native(response["result"].get("html", ""), plan)
            response.update(formatVerification="verified" if checked["verified"] else "needs-native-formatting", formatCheck=checked)
        else:
            response = bridge(request, args.timeout)
        if request["action"] == "create":
            created = response["result"]
            matches = created.get("title") == request["title"] and plain_html(request["html"]) == " ".join(created.get("plaintext", "").split())
            if request.get("markdownRendered"):
                matches = matches and structure(request["html"]) == structure(created.get("html", ""))
            response["verification"] = "verified" if matches else "needs-review"
            if not matches:
                response.update(ok=False, error={"code": "CREATE_READBACK_MISMATCH", "message": "新笔记已创建，但标题/正文未通过核验；请核对，勿重复创建。"})
        if request["action"] == "exportAttachment":
            exported = Path(request["file"])
            if not exported.is_file():
                raise NotesError("EXPORT_NOT_FOUND", "导出命令返回，但目标文件不存在。")
            response["result"].update(bytes=exported.stat().st_size,
                sha256=hashlib.sha256(exported.read_bytes()).hexdigest())
        if before is not None:
            try:
                response = verify(request, response, before, args.timeout)
            except NotesError as exc:
                exc.payload["outcomeUnknown"] = True
                exc.payload["message"] += " 写入可能已完成，请核对后再决定，勿直接重试。"
                raise
        response["action"] = request["action"]
        if request["action"] in {"create", "update"}:
            response.update(formatMode=request["formatMode"], formatVerification=request["formatVerification"],
                            nativeFormatPlan=request["nativeFormatPlan"], canPastePlaintext=request["canPastePlaintext"])
            if request.get("canPastePlaintext"):
                response["nativePlaintext"] = request["nativePlaintext"]
        if before is not None:
            response.update(backupPath=request["backupPath"],
                            backupSha256=hashlib.sha256(Path(request["backupPath"]).read_bytes()).hexdigest())
    except NotesError as exc:
        response = {"ok": False, "error": exc.payload}
        if request and request.get("backupPath"):
            response["backupPath"] = request["backupPath"]
    except (OSError, ValueError, TypeError) as exc:
        response = {"ok": False, "error": {"code": "LOCAL_ERROR", "message": str(exc)}}
    try:
        if log:
            response["logPath"] = str(log)
            save_json(log / "result.json", response)
        if args.output:
            response["outputPath"] = str(absolute(args.output))
            save_json(args.output, response)
    except (OSError, NotesError) as exc:
        response = {"ok": False, "error": {"code": "LOG_WRITE_FAILED", "message": str(exc),
                    "outcomeUnknown": bool(request and request["action"] in WRITES)}}
    summary = compact(response) if args.output or (request and request["action"] in WRITES) else response
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if response.get("ok") is True else 1


if __name__ == "__main__":
    sys.exit(main())

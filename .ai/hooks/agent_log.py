#!/usr/bin/env python3
"""Team activity log hook for Claude Code and Codex.

Wired up in .claude/settings.json and .codex/hooks.json:
    agent_log.py <claude|codex>      (reads the hook's JSON payload on stdin)

UserPromptSubmit -> marks you as "working" in .ai/now.md
Stop             -> adds a short entry at the top of .ai/log.md, marks you "idle",
                    and writes the session to .ai/sessions/ (secrets redacted):
                    <tool>-<user>-<id>.md    readable conversation for people
                    <tool>-<user>-<id>.jsonl raw copy for agents

It must never disturb the agent: no stdout output, always exit 0,
errors go to .ai/.hook-errors.log. Python 3.8+ (works with macOS /usr/bin/python3).
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

MAX_REPLY = 1500         # chars of the final reply kept when there is no Handoff block
MAX_REPLY_WITH_HANDOFF = 500
MAX_HANDOFF = 3000
MAX_FILES = 15
MAX_CMDS = 5
KEEP_ENTRIES = 50        # older entries move to .ai/archive/YYYY-MM.md
MAX_SESSION_BYTES = 50 * 1024 * 1024

SECRET_PATTERNS = [
    re.compile(r"sk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{30,}"),
    re.compile(r"(?:AKIA|ASIA)[A-Z0-9]{16}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    re.compile(r"hf_[A-Za-z0-9]{30,}"),
    re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)((?:api[_-]?key|secret|token|password|passwd)[\"']?\s*[:=]\s*[\"']?)([^\s\"']{8,})"),
]


def redact(s):
    for p in SECRET_PATTERNS:
        if p.groups >= 2:
            s = p.sub(lambda m: m.group(1) + "[REDACTED]", s)
        else:
            s = p.sub("[REDACTED]", s)
    return s


def repo_root(cwd):
    # The hook always lives inside the repo it logs for; trust that first.
    # CLAUDE_PROJECT_DIR can point elsewhere (e.g. a Claude app scratch workspace).
    here = Path(__file__).resolve().parents[2]
    if (here / ".ai").is_dir():
        return here
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env and (Path(env) / ".ai").is_dir():
        return Path(env)
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd or None,
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return Path(out.stdout.strip())
    except Exception:
        pass
    return Path(__file__).resolve().parents[2]


def read_jsonl(path):
    recs = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    recs.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return recs


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for c in content:
            if isinstance(c, dict) and c.get("type") in ("text", "output_text", "input_text"):
                parts.append(c.get("text", ""))
            elif isinstance(c, str):
                parts.append(c)
        return "\n".join(p for p in parts if p)
    return ""


WRAPPER_RE = re.compile(r"<([A-Za-z_][\w-]*)\b[^>]*>.*?</\1>", re.S)


def clean_user_text(t):
    """Drop app/system-injected blocks (<system-reminder>, <environment_context>, AGENTS.md dumps)."""
    t = WRAPPER_RE.sub("", t or "").strip()
    if t.startswith("# AGENTS.md instructions") or "<INSTRUCTIONS>" in t:
        return ""
    return t


def parse_ts(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


PATCH_FILE_RE = re.compile(r"\*\*\* (?:Update|Add|Delete) File: (\S+)")


def parse_claude(recs):
    """Return dict(prompt, reply, files, cmds, start) for the last turn."""
    start_idx, prompt, start = None, "", None
    for i, r in enumerate(recs):
        if r.get("type") != "user" or r.get("isMeta") or r.get("isSidechain"):
            continue
        msg = r.get("message") or {}
        content = msg.get("content")
        if isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
            continue
        t = clean_user_text(text_of(content))
        if not t:   # only system/command wrappers
            continue
        start_idx, prompt, start = i, t, parse_ts(r.get("timestamp"))
    files, cmds, reply = [], [], ""
    for r in recs[(start_idx or 0):]:
        if r.get("type") != "assistant" or r.get("isSidechain"):
            continue
        content = (r.get("message") or {}).get("content") or []
        if not isinstance(content, list):
            continue
        txt = text_of(content).strip()
        if txt:
            reply = txt
        for c in content:
            if not isinstance(c, dict) or c.get("type") != "tool_use":
                continue
            inp = c.get("input") or {}
            name = c.get("name", "")
            if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
                p = inp.get("file_path") or inp.get("notebook_path")
                if p:
                    files.append(p)
            elif name == "Bash" and inp.get("command"):
                cmds.append(inp["command"])
    return {"prompt": prompt, "reply": reply, "files": files, "cmds": cmds, "start": start}


def parse_codex(recs):
    start_idx, prompt, start = None, "", None
    for i, r in enumerate(recs):
        p = r.get("payload") if isinstance(r.get("payload"), dict) else {}
        if r.get("type") == "response_item" and p.get("type") == "message" and p.get("role") == "user":
            t = clean_user_text(text_of(p.get("content")))
            if t:
                start_idx, prompt, start = i, t, parse_ts(r.get("timestamp"))
    files, cmds, reply = [], [], ""
    for r in recs[(start_idx or 0):]:
        p = r.get("payload") if isinstance(r.get("payload"), dict) else {}
        if r.get("type") != "response_item":
            continue
        typ = p.get("type")
        if typ == "message" and p.get("role") == "assistant":
            t = text_of(p.get("content")).strip()
            if t:
                reply = t
        elif typ in ("custom_tool_call", "function_call", "local_shell_call"):
            raw = p.get("input") or p.get("arguments") or ""
            if not isinstance(raw, str):
                raw = json.dumps(raw)
            files += PATCH_FILE_RE.findall(raw)
            cmd = None
            try:
                a = json.loads(raw)
                if isinstance(a, dict):
                    cmd = a.get("cmd") or a.get("command")
                    if isinstance(cmd, list):
                        cmd = " ".join(map(str, cmd))
            except ValueError:
                if p.get("name") in ("exec", "shell", "exec_command") and "*** Begin Patch" not in raw:
                    cmd = raw
            if cmd:
                cmds.append(str(cmd))
    return {"prompt": prompt, "reply": reply, "files": files, "cmds": cmds, "start": start}


HANDOFF_RE = re.compile(r"^#{2,4}\s*Handoff\b.*$", re.M | re.I)


def split_handoff(reply):
    m = HANDOFF_RE.search(reply)
    if not m:
        return reply, ""
    return reply[:m.start()].rstrip(), reply[m.end():].strip()


def clip(s, n):
    s = s.strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def one_line(s, n):
    return clip(" ".join(s.split()), n)


def rel(p, root):
    try:
        return str(Path(p).resolve().relative_to(root.resolve()))
    except Exception:
        return str(p)


def dedupe(seq):
    seen, out = set(), []
    for x in seq:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


class Locked:
    def __init__(self, path):
        self.path = path

    def __enter__(self):
        self.f = open(self.path, "a")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def write_text(path, text):
    tmp = path.with_suffix(path.suffix + ".tmp-%d" % os.getpid())
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o664)
    except OSError:
        pass


LOG_HEADER = "# Team agent log\n\nNewest first. Written automatically by `.ai/hooks/agent_log.py`. Keeps the latest %d entries; older ones move to `.ai/archive/`.\n\n" % KEEP_ENTRIES
ARCHIVE_HEADER = "# Team agent log archive {month}\n\nNewest first. Entries that dropped out of `.ai/log.md`.\n\n"
# Only real entry headers ("### 11-27 17:11 · name · ...") start an entry, so
# headings inside a quoted reply can't split it.
ENTRY_RE = re.compile(r"(?m)^(?=### \d\d-\d\d \d\d:\d\d · )")


def split_entries(body):
    parts = ENTRY_RE.split(body)
    return parts[0], [e.rstrip() + "\n\n" for e in parts[1:] if e.strip()]


def demote_headings(text):
    """Turn markdown headings in quoted text into bold lines so they don't break the log's structure."""
    return re.sub(r"(?m)^#{1,6}\s+(.+?)\s*#*\s*$", r"**\1**", text)


def append_log(ai, entry):
    """Insert a new entry at the top of log.md; push the oldest past KEEP_ENTRIES to the archive."""
    log = ai / "log.md"
    _, entries = split_entries(log.read_text(encoding="utf-8")) if log.exists() else ("", [])
    entries.insert(0, entry.rstrip() + "\n\n")
    if len(entries) > KEEP_ENTRIES:
        entries, old = entries[:KEEP_ENTRIES], entries[KEEP_ENTRIES:]
        month = datetime.now().strftime("%Y-%m")
        arch = ai / "archive" / (month + ".md")
        arch.parent.mkdir(parents=True, exist_ok=True)
        _, archived = split_entries(arch.read_text(encoding="utf-8")) if arch.exists() else ("", [])
        write_text(arch, ARCHIVE_HEADER.format(month=month) + "".join(old + archived))
    write_text(log, LOG_HEADER + "".join(entries))


def update_now(ai, user, tool, status, task):
    state_f = ai / ".now.json"
    try:
        state = json.loads(state_f.read_text()) if state_f.exists() else {}
    except ValueError:
        state = {}
    key = "%s/%s" % (user, tool)
    state[key] = {"user": user, "tool": tool, "status": status,
                  "since": datetime.now().strftime("%H:%M"), "task": task}
    write_text(state_f, json.dumps(state, indent=1))
    rows = ["# Right now\n", "| who | tool | status | since | task |", "|---|---|---|---|---|"]
    for v in sorted(state.values(), key=lambda v: (v["status"] != "working", v["user"])):
        icon = "🟢 working" if v["status"] == "working" else "⚪ idle"
        rows.append("| %s | %s | %s | %s | %s |" % (v["user"], v["tool"], icon, v["since"],
                                                    v["task"].replace("|", "/")))
    write_text(ai / "now.md", "\n".join(rows) + "\n")


def tool_summary(name, inp):
    """One short line describing a tool call."""
    if isinstance(inp, str):
        files = PATCH_FILE_RE.findall(inp)
        if files:
            return "patch: " + ", ".join(files[:5])
        try:
            inp = json.loads(inp)
        except ValueError:
            return one_line(inp, 120)
    if not isinstance(inp, dict):
        return ""
    for k in ("file_path", "notebook_path", "path", "cmd", "command", "pattern", "url", "query",
              "description", "prompt"):
        v = inp.get(k)
        if v:
            if isinstance(v, list):
                v = " ".join(map(str, v))
            return one_line(str(v), 120)
    return ""


def render_md(tool, user, sid, recs):
    """Readable markdown version of a session: prompts, replies, one line per tool call."""
    out = ["# %s · %s · session %s\n" % (tool, user, sid or "unknown"),
           "_Generated by `.ai/hooks/agent_log.py` after each turn. Tool calls shortened to one line; "
           "secrets redacted. Raw version: the `.jsonl` file next to this one._\n"]

    def user_msg(text, ts):
        t = datetime.fromtimestamp(ts).strftime("%m-%d %H:%M") if ts else ""
        out.append("\n---\n\n## 🧑 %s %s\n\n%s\n" % (user, t, text.strip()))

    def agent_msg(text):
        out.append("\n**🤖 %s:**\n\n%s\n" % (tool, text.strip()))

    def tool_line(name, summary):
        out.append("- 🔧 `%s` %s" % (name, ("`%s`" % summary.replace("`", "'")) if summary else ""))

    for r in recs:
        if tool == "codex":
            p = r.get("payload") if isinstance(r.get("payload"), dict) else {}
            if r.get("type") != "response_item":
                continue
            typ = p.get("type")
            if typ == "message" and p.get("role") in ("user", "assistant"):
                t = text_of(p.get("content")).strip()
                if p.get("role") == "user":
                    t = clean_user_text(t)
                if not t:
                    continue
                if p["role"] == "user":
                    user_msg(t, parse_ts(r.get("timestamp")))
                else:
                    agent_msg(t)
            elif typ in ("custom_tool_call", "function_call", "local_shell_call"):
                tool_line(p.get("name", typ), tool_summary(p.get("name", ""), p.get("input") or p.get("arguments") or ""))
        else:
            if r.get("isSidechain") or r.get("isMeta"):
                continue
            msg = r.get("message") or {}
            content = msg.get("content")
            if r.get("type") == "user":
                if isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
                    continue
                t = clean_user_text(text_of(content))
                if t:
                    user_msg(t, parse_ts(r.get("timestamp")))
            elif r.get("type") == "assistant" and isinstance(content, list):
                for c in content:
                    if not isinstance(c, dict):
                        continue
                    if c.get("type") == "text" and c.get("text", "").strip():
                        agent_msg(c["text"])
                    elif c.get("type") == "tool_use":
                        tool_line(c.get("name", "tool"), tool_summary(c.get("name", ""), c.get("input") or {}))
    return redact("\n".join(out) + "\n")


def copy_session(ai, tool, user, sid, src, recs):
    """Write .ai/sessions/<tool>-<user>-<sid>.jsonl (raw) and .md (readable). Returns the .md path."""
    try:
        if not src or not os.path.isfile(src) or os.path.getsize(src) > MAX_SESSION_BYTES:
            return None
        dest_dir = ai / "sessions"
        dest_dir.mkdir(exist_ok=True)
        base = "%s-%s-%s" % (tool, user, sid or "unknown")
        with open(src, encoding="utf-8", errors="replace") as f:
            write_text(dest_dir / (base + ".jsonl"), redact(f.read()))
        md = dest_dir / (base + ".md")
        write_text(md, render_md(tool, user, sid, recs))
        return md
    except Exception:
        return None


def main():
    tool = sys.argv[1] if len(sys.argv) > 1 else "agent"
    raw = sys.stdin.read()
    payload = json.loads(raw) if raw.strip() else {}
    event = payload.get("hook_event_name", "")
    cwd = payload.get("cwd") or os.getcwd()
    root = repo_root(cwd)
    ai = root / ".ai"
    ai.mkdir(exist_ok=True)
    user = os.environ.get("CTRLTEAM_NAME") or os.environ.get("USER") or "unknown"

    with Locked(ai / ".lock"):
        if event == "UserPromptSubmit":
            update_now(ai, user, tool, "working", one_line(redact(payload.get("prompt", "")), 80))
            return
        if event != "Stop":
            return

        tpath = payload.get("transcript_path")
        recs = read_jsonl(tpath) if tpath else []
        turn = parse_codex(recs) if tool == "codex" else parse_claude(recs)
        reply = payload.get("last_assistant_message") or turn["reply"] or ""
        reply, handoff = split_handoff(redact(reply))
        reply, handoff = demote_headings(reply), demote_headings(handoff)
        prompt = redact(turn["prompt"] or "")

        now = time.time()
        mins = ""
        if turn["start"] and 0 <= now - turn["start"] < 12 * 3600:
            mins = " · %d min" % max(1, round((now - turn["start"]) / 60))
        icon = "🟣" if tool == "claude" else "🟢" if tool == "codex" else "⚫"
        lines = ["### %s · %s · %s %s%s" % (datetime.now().strftime("%m-%d %H:%M"), user, icon, tool, mins)]
        if prompt:
            lines.append("**Asked:** " + one_line(prompt, 300))
        files = dedupe(rel(f, root) for f in turn["files"])
        if files:
            more = " (+%d more)" % (len(files) - MAX_FILES) if len(files) > MAX_FILES else ""
            lines.append("**Files:** " + ", ".join("`%s`" % f for f in files[:MAX_FILES]) + more)
        cmds = dedupe(one_line(redact(c), 90) for c in turn["cmds"])
        if cmds:
            lines.append("**Ran:** " + "; ".join("`%s`" % c.replace("`", "'") for c in cmds[:MAX_CMDS]))
        if handoff:
            if reply:
                lines.append("**Reply:** " + clip(reply, MAX_REPLY_WITH_HANDOFF))
            lines.append("**Handoff:**\n" + clip(handoff, MAX_HANDOFF))
        elif reply:
            lines.append("**Reply:**\n" + clip(reply, MAX_REPLY))
        dest = copy_session(ai, tool, user, payload.get("session_id"), tpath, recs)
        if dest:
            lines.append("**Session:** `%s`" % rel(dest, root))
        append_log(ai, "\n".join(lines))
        update_now(ai, user, tool, "idle", one_line(prompt, 80))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        try:
            p = Path(__file__).resolve().parents[1] / ".hook-errors.log"
            with open(p, "a") as f:
                f.write("%s %s\n" % (datetime.now().isoformat(), traceback.format_exc()))
        except Exception:
            pass
    sys.exit(0)

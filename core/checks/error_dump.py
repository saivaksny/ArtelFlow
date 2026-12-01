#!/usr/bin/env python3
"""Кладёт сырой дамп ошибки агента в errors/ репозитория ArtelFlow.

Запуск: python core/checks/error_dump.py "<фраза из реплики, с которой
началась задача>" [--key <КЛЮЧ>] [--publish]

Дамп идёт от последней реплики пользователя с этой фразой до конца сессии.
Выводы инструментов и размышления в дамп не попадают, секреты маскируются.
По умолчанию дамп только записывается. --publish коммитит и пушит его:
включай, если команда договорилась делиться буфером через общий репозиторий.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ERRORS = ROOT / "errors"

SECRETS = re.compile(
    r"(?i)(gh[pousr]_\w+|github_pat_\w+|sk-[\w-]{16,}|bearer\s+\S+"
    r"|(?:password|passwd|пароль|token|secret|api[_-]?key)\s*[=:]\s*\S+"
    r"|\w+://[^\s:/@]+:[^\s@]+@)"
)
SERVICE = re.compile(r"(?s)<(system-reminder|task-notification)>.*?</\1>")
TOOL_FIELDS = {
    "Bash": "description",
    "PowerShell": "description",
    "Agent": "description",
    "Read": "file_path",
    "Edit": "file_path",
    "Write": "file_path",
    "Grep": "pattern",
    "Glob": "pattern",
}


def session_file(session_id):
    found = list((Path.home() / ".claude" / "projects").glob(f"*/{session_id}*.jsonl"))
    if not found:
        sys.exit(f"Лог сессии {session_id} не найден.")
    return found[0]


def clean(text):
    return SECRETS.sub("***", SERVICE.sub("", text)).strip()


def tool_line(block):
    name = block.get("name", "")
    value = (block.get("input") or {}).get(TOOL_FIELDS.get(name, ""), "")
    return f"[{name}] {clean(str(value))}".rstrip()


def read_turns(path):
    """Возвращает реплики сессии: (автор, текст, модель, время)."""
    turns, seen = [], set()
    with open(path, encoding="utf-8") as log:
        for line in log:
            entry = json.loads(line)
            if entry.get("type") not in ("user", "assistant") or entry.get("isSidechain"):
                continue
            if entry.get("isMeta") or entry.get("isCompactSummary") or entry.get("uuid") in seen:
                continue
            seen.add(entry.get("uuid"))
            message = entry.get("message") or {}
            content = message.get("content")
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
            who = "Пользователь" if entry["type"] == "user" else "Агент"
            for block in blocks:
                kind = block.get("type")
                if kind == "text":
                    text = clean(block.get("text", ""))
                elif kind == "tool_use":
                    text = tool_line(block)
                else:
                    continue
                if text:
                    turns.append((who, text, message.get("model"), entry.get("timestamp", "")))
    return turns


def git(*args, check=True):
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], check=check, capture_output=True, text=True, encoding="utf-8"
    )


def publish(path, key):
    relative = path.relative_to(ROOT).as_posix()
    upstream = git("rev-list", "--count", "@{u}..HEAD").stdout.strip()
    git("add", "--", relative)
    git("commit", "-m", f"errors: дамп {key}", "--", relative)
    if upstream != "0":
        return "закоммичен; в master есть неопубликованные коммиты, уйдёт с ближайшим push"
    git("pull", "--rebase", "--autostash")
    if git("push", check=False).returncode:
        git("pull", "--rebase", "--autostash")
        git("push")
    return "опубликован"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("start", help="фраза из реплики, с которой началась задача")
    parser.add_argument("--key", default="no-task", help="ключ задачи, например MAIN-12")
    parser.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"))
    parser.add_argument("--publish", action="store_true", help="закоммитить и запушить дамп")
    args = parser.parse_args()
    if not args.session:
        sys.exit("Не задан id сессии: нет CLAUDE_CODE_SESSION_ID, передай --session.")

    turns = read_turns(session_file(args.session))
    phrase = args.start.casefold()
    starts = [i for i, t in enumerate(turns) if t[0] == "Пользователь" and phrase in t[1].casefold()]
    if not starts:
        sys.exit(f"Реплика с фразой «{args.start}» не найдена.")
    part = turns[starts[-1]:]

    models = [t[2] for t in part if t[0] == "Агент" and t[2]]
    head = [
        "---",
        f"задача: {args.key}",
        f"участник: {git('config', 'user.name', check=False).stdout.strip() or 'не задан'}",
        f"модель: {models[-1] if models else 'неизвестна'}",
        f"сессия: {args.session}",
        f"правила: {git('rev-parse', '--short', 'HEAD').stdout.strip()}",
        "---",
    ]
    body = [f"{who}: {text}" for who, text, _, _ in part]

    ERRORS.mkdir(exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    path = ERRORS / f"{stamp}-{args.key}.md"
    path.write_text("\n".join(head) + "\n\n" + "\n\n".join(body) + "\n", encoding="utf-8", newline="\n")
    state = publish(path, args.key) if args.publish else "записан"
    print(f"{path.relative_to(ROOT).as_posix()}: {state}, реплик {len(part)}")


if __name__ == "__main__":
    main()

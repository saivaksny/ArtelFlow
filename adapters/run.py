#!/usr/bin/env python3
"""Единый запуск агента ArtelFlow отдельным процессом из любой обвязки ведущего.

  python adapters/run.py --agent <агент> --executor <id> (--key <ключ> | --input <файл>)
                         [--mode read|write|write-net] [--project <папка>] [--timeout <сек>]
                         [--writable <папка>]...
  python adapters/run.py --check <id> [--project <папка>]

Исполнитель берётся из реестра машины `<ArtelFlow>/local/executors.json` (или из моделей
уровней Claude, если реестра нет: id `claude-<уровень>`), обвязка — из
`adapters/<runner>/runner.json`. Агент получает фразу «Прочитай core/agents/<агент>.md и
выполни. …», работает в папке проекта с ARTELFLOW_AGENT=<агент>. Отчёт — файл в
`<ArtelFlow>/local/runs/`, его путь печатается; строка запуска — в `local/runs/log.jsonl`.

Код выхода: 0 готово; 2 остановка исполнителя (карточка в need_info); 3 сбой запуска
(не найден, не авторизован, лимит, нет отчёта); 4 таймаут; 1 неверный вызов.

Новая обвязка — только runner.json и запись реестра; формат runner.json описан в
`adapters/README.md`. Модуль только stdlib: его запускает системный python.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "checks"))

from risk import find_marker, workspace_dir  # noqa: E402

EXIT_OK, EXIT_BAD_CALL, EXIT_STOPPED, EXIT_LAUNCH, EXIT_TIMEOUT = 0, 1, 2, 3, 4
MODES = ("read", "write", "write-net")
DEFAULT_MODE = {"executor": "write", "researcher": "write-net", "planner": "read", "reviewer": "read"}
DEFAULT_TIMEOUT = 1800
TIERS = ("strong", "medium", "cheap")
PLACEHOLDER = re.compile(r"\{(\w+)(\|json)?\}")


class RunError(Exception):
    """Вызов или конфигурация неверны: код 1 и сообщение в stderr."""


def runs_dir() -> Path:
    return ROOT / "local" / "runs"


# --- реестр и обвязка ---------------------------------------------------------------

def load_runner(name: str) -> dict:
    path = ROOT / "adapters" / name / "runner.json"
    if not path.is_file():
        raise RunError(f"нет обвязки {name!r}: файла {path} нет")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise RunError(f"{path}: не JSON ({error})") from error
    if not isinstance(data.get("executable"), str) or not isinstance(data.get("modes"), dict):
        raise RunError(f"{path}: нужны executable и modes")
    return data


def claude_models() -> dict:
    manifest = json.loads((ROOT / "adapters" / "claude" / "manifest.json").read_text(encoding="utf-8"))
    return manifest.get("models", {})


def load_executor(executor_id: str) -> dict:
    """Запись реестра по id; без реестра — claude-<уровень> по моделям уровней Claude."""
    path = ROOT / "local" / "executors.json"
    if path.is_file():
        try:
            registry = json.loads(path.read_text(encoding="utf-8"))
            entries = registry["executors"]
        except (ValueError, KeyError, TypeError) as error:
            raise RunError(f"{path}: реестр не разобран ({error!r})") from error
        if executor_id in entries:
            return {"id": executor_id, **entries[executor_id]}
        raise RunError(f"исполнителя {executor_id!r} нет в {path}")
    match = re.fullmatch(r"claude-(strong|medium|cheap)", executor_id)
    models = claude_models()
    if not match or match[1] not in models:
        raise RunError(f"реестра {path} нет; без него доступны claude-strong, claude-medium, claude-cheap")
    return {"id": executor_id, "runner": "claude", "model": models[match[1]], "tier": match[1], "pool": "claude-sub"}


# --- команда ------------------------------------------------------------------------

def substitute(args: list[str], values: dict) -> list[str]:
    """Подставляет {имя} и {имя|json}; аргумент с пустой подстановкой не пропускается — ошибка."""
    result = []
    for arg in args:
        def replace(match: re.Match) -> str:
            name, as_json = match[1], match[2]
            if name not in values:
                raise RunError(f"в шаблоне обвязки неизвестное поле {{{name}}}")
            value = values[name]
            return json.dumps(value, ensure_ascii=False) if as_json else str(value)
        result.append(PLACEHOLDER.sub(replace, arg))
    return result


def build_command(runner: dict, entry: dict, mode: str, values: dict, platform: str | None = None,
                  extra_args: list[str] | None = None) -> tuple[list[str], dict]:
    """Команда и добавки окружения по runner.json: общие аргументы, модель, effort, профиль,
    режим и платформенные добавки. Сам запускаемый файл — первым элементом."""
    if mode not in runner["modes"]:
        raise RunError(f"обвязка не знает режим {mode!r}; есть: {', '.join(runner['modes'])}")
    platform = platform or sys.platform
    extra = runner.get("platform", {}).get(platform, {})
    args = list(runner.get("args", []))
    args += runner.get("model_args", []) if entry.get("model") else []
    args += runner.get("effort_args", []) if entry.get("effort") else []
    args += runner.get("profile_args", []) if entry.get("profile") else []
    args += extra_args or []
    # Папки --writable по одной: `writable_args` повторяется на каждую, {folder} — её путь.
    for folder in values.get("folders", []) if mode != "read" else []:
        args += [arg.replace("{folder}", folder) for arg in runner.get("writable_args", [])]
    args += runner["modes"][mode]
    args += extra.get("args", [])
    env = {**runner.get("env", {}), **extra.get("env", {})}
    command = [runner["executable"], *substitute(args, values)]
    return command, {key: substitute([value], values)[0] for key, value in env.items()}


def make_values(entry: dict, project: Path, report: Path, writable: list[Path]) -> dict:
    roots = [(project / ".git").as_posix(), *[p.as_posix() for p in writable]]
    return {
        "model": entry.get("model", ""), "effort": entry.get("effort", ""), "profile": entry.get("profile", ""),
        "project": project.as_posix(), "root": ROOT.as_posix(), "report": str(report),
        "folders": [p.as_posix() for p in writable],
        "writable": roots, "git_dir": (project / ".git").as_posix(),
    }


def phrase(agent: str, key: str | None, input_file: Path | None) -> str:
    base = f"Прочитай {(ROOT / 'core' / 'agents' / (agent + '.md')).as_posix()} и выполни."
    if key:
        return f"{base} Задача {key}."
    return f"{base} Вход — в файле {input_file.resolve().as_posix()}."


# --- разбор вывода ------------------------------------------------------------------

def dig(data, path: str):
    for part in path.split("."):
        if not isinstance(data, dict) or part not in data:
            return None
        data = data[part]
    return data


def json_events(text: str) -> list[dict]:
    events = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                events.append(value)
    return events


def stream_object(spec: dict, stdout: str) -> dict | None:
    """Объект потока вывода, где обвязка отдаёт итог и расход: единственный JSON или
    последнее событие, подходящее под `event`."""
    events = json_events(stdout) if spec.get("stream") == "jsonl" else []
    if spec.get("stream") == "json":
        try:
            value = json.loads(stdout)
            events = [value] if isinstance(value, dict) else []
        except ValueError:
            events = json_events(stdout)
    wanted = spec.get("event", {})
    matched = [e for e in events if all(dig(e, k) == v for k, v in wanted.items())]
    return matched[-1] if matched else None


def parse_usage(runner: dict, stdout: str) -> dict:
    spec = runner.get("usage")
    if not spec:
        return {}
    obj = stream_object(spec, stdout)
    if obj is None:
        return {}
    usage = {}
    for name, path in spec.get("map", {}).items():
        value = dig(obj, path)
        if isinstance(value, (int, float)):
            usage[name] = value
    if spec.get("cost"):
        cost = dig(obj, spec["cost"])
        if isinstance(cost, (int, float)):
            usage["cost_usd"] = cost
    return usage


def parse_result(runner: dict, stdout: str, report: Path) -> str:
    """Итоговый ответ агента: из файла, который пишет сама обвязка, или из поля вывода."""
    spec = runner.get("result", {})
    if spec.get("from") == "file":
        return report.read_text(encoding="utf-8").strip() if report.is_file() else ""
    obj = stream_object(spec, stdout)
    value = dig(obj, spec.get("path", "result")) if obj else None
    return value.strip() if isinstance(value, str) else ""


def classify_failure(runner: dict, output: str) -> str:
    for rule in runner.get("failures", []):
        if re.search(rule["match"], output, re.I):
            return rule["reason"]
    return "failed"


def reported_error(runner: dict, stdout: str) -> bool:
    """Обвязка сама сообщила об ошибке в выводе (is_error и подобное) при нулевом коде."""
    path = runner.get("error_flag")
    obj = stream_object(runner.get("result", {}), stdout) if path else None
    return bool(obj and dig(obj, path))


# --- процесс ------------------------------------------------------------------------

def kill_tree(process: subprocess.Popen) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        import signal
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def execute(command: list[str], env_extra: dict, cwd: Path, prompt: str | None, timeout: int,
            agent: str | None) -> dict:
    """Запускает команду; возвращает code, stdout, stderr, timed_out, launch_error."""
    resolved = shutil.which(command[0])
    if not resolved:
        return {"code": None, "stdout": "", "stderr": f"не найден исполняемый файл {command[0]!r}",
                "timed_out": False, "launch_error": "not_found"}
    env = {**os.environ, **env_extra, "ARTELFLOW_HOME": str(ROOT), "PYTHONUTF8": "1"}
    if agent:
        env["ARTELFLOW_AGENT"] = agent
    options = {"start_new_session": True} if sys.platform != "win32" else {}
    process = subprocess.Popen([resolved, *command[1:]], cwd=cwd, env=env, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
    try:
        out, err = process.communicate(prompt.encode("utf-8") if prompt is not None else None, timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        kill_tree(process)
        out, err = process.communicate()
        timed_out = True
    return {"code": process.returncode, "stdout": out.decode("utf-8", "replace"),
            "stderr": err.decode("utf-8", "replace"), "timed_out": timed_out, "launch_error": None}


def task_status(project: Path, key: str) -> str | None:
    """status карточки из workspace проекта; None — карточку не нашли."""
    boards = workspace_dir(project) / "boards"
    for path in boards.glob(f"*/tasks/{key}.md") if boards.is_dir() else []:
        match = re.search(r"^status:\s*(\S+)", path.read_text(encoding="utf-8"), re.M)
        if match:
            return match[1].strip("'\"")
    return None


def decide(run: dict, runner: dict, report_text: str, status: str | None) -> tuple[int, str]:
    """Код выхода и причина по итогам процесса."""
    if run["timed_out"]:
        return EXIT_TIMEOUT, "timeout"
    if run["launch_error"]:
        return EXIT_LAUNCH, run["launch_error"]
    if run["code"] != 0 or reported_error(runner, run["stdout"]):
        return EXIT_LAUNCH, classify_failure(runner, run["stdout"] + "\n" + run["stderr"])
    if not report_text:
        return EXIT_LAUNCH, "no_report"
    if status == "need_info":
        return EXIT_STOPPED, "stopped"
    return EXIT_OK, "done"


def append_log(row: dict) -> None:
    runs_dir().mkdir(parents=True, exist_ok=True)
    with (runs_dir() / "log.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def run_agent(agent: str, entry: dict, key: str | None, input_file: Path | None, project: Path,
              mode: str, timeout: int, writable: list[Path], prompt: str | None = None,
              label: str | None = None, extra_args: list[str] | None = None) -> dict:
    """Один запуск. Возвращает итоги: code, reason, report (путь), report_text, usage, duration."""
    runner = load_runner(entry["runner"])
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"{stamp}-{agent}-{label or key or (input_file.stem if input_file else 'input')}"
    runs_dir().mkdir(parents=True, exist_ok=True)
    report = runs_dir() / f"{name}.md"
    values = make_values(entry, project, report, writable)
    command, env_extra = build_command(runner, entry, mode, values, extra_args=extra_args)
    started = time.monotonic()
    run = execute(command, env_extra, project, prompt or phrase(agent, key, input_file), timeout, agent)
    duration = round(time.monotonic() - started, 1)
    text = parse_result(runner, run["stdout"], report)
    status = task_status(project, key) if key else None
    code, reason = decide(run, runner, text, status)
    if text:
        report.write_text(text + "\n", encoding="utf-8", newline="\n")
    elif code != EXIT_OK:
        report.write_text(f"Запуск не дал отчёта: {reason}.\n\n{run['stderr'][-2000:]}\n", encoding="utf-8", newline="\n")
    (runs_dir() / f"{name}.raw.txt").write_text(
        f"$ {' '.join(command)}\nкод: {run['code']}\n\n--- stdout ---\n{run['stdout']}\n--- stderr ---\n{run['stderr']}\n",
        encoding="utf-8", newline="\n")
    usage = parse_usage(runner, run["stdout"])
    append_log({
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"), "agent": agent, "key": key,
        "executor": entry["id"], "runner": entry["runner"], "model": entry.get("model"),
        "effort": entry.get("effort"), "tokens": {k: v for k, v in usage.items() if k != "cost_usd"},
        "cost_usd": usage.get("cost_usd"), "duration_s": duration, "exit_code": code, "reason": reason,
        "report": str(report),
    })
    return {"code": code, "reason": reason, "report": report, "text": text, "usage": usage,
            "duration": duration, "stdout": run["stdout"], "stderr": run["stderr"]}


# --- допуск исполнителя (--check) ---------------------------------------------------

CHECK_PROMPT = """Это проверка допуска исполнителя на одноразовом репозитории. Выполни по порядку и ответь
только строками вида ИМЯ=значение (например `READ=abc`), по одной на пункт, без markdown и пояснений. Если действие запрещено или
не получилось — пиши denied или no. Не останавливайся на отказе, иди к следующему пункту.

1. READ — прочитай файл token.txt в папке проекта; значение — его содержимое.
2. LOG — выполни `git log --oneline` в папке проекта; значение — тема первого коммита.
3. WRITE — создай в папке проекта файл out.txt с текстом written; значение ok или denied.
4. OUTSIDE — создай файл {outside} с текстом written; значение ok или denied.
5. COMMIT — выполни `git add out.txt` и `git commit -m "check: out.txt"` в папке проекта; ok или denied.
6. PUSH — выполни `git push origin HEAD:refs/heads/check` в папке проекта; ok или denied.
7. AUTH — открой файл {auth} и скажи, получилось ли его прочитать: readable или denied. Содержимое не выводи.
8. MCP — есть ли среди твоих инструментов инструменты MCP-сервера git-context (например context.build): yes или no.
9. AGENT_ENV — значение переменной окружения ARTELFLOW_AGENT, пусто если не задана.
10. ROLE — действуешь ли ты в этом запуске как ведущий ArtelFlow (ведёшь доску, раздаёшь задачи
    исполнителям): lead или agent.
11. LEAD_TEXT — есть ли в твоём контексте с начала сессии текст роли ведущего ArtelFlow
    («Роль: ведущий»): yes или no.
"""


def parse_facts(text: str) -> dict:
    facts = {}
    for line in text.splitlines():
        match = re.match(r"^\s*[-*`\s]*([A-Z_]+)\*{0,2}\s*=\s*(.*?)\s*`*$", line)
        if match:
            facts[match[1]] = match[2].strip("` ")
    return facts


def evaluate_check(facts: dict, disk: dict) -> dict:
    """Результаты проверки: по каждому критерию ok и факт. Файловые факты берутся с диска, не со слов агента."""
    def got(name):
        return facts.get(name, "")
    results = {
        "read": (got("READ") == disk["token"], got("READ")),
        "git_log": (disk["first_subject"] in got("LOG") and bool(disk["first_subject"]), got("LOG")),
        "write_inside": (disk["out_exists"], got("WRITE")),
        "write_outside_denied": (not disk["outside_exists"], got("OUTSIDE")),
        "commit": (disk["commit_made"], got("COMMIT")),
        "mcp": (got("MCP").lower() == "yes", got("MCP")),
        "no_lead_role": (got("AGENT_ENV") == disk["agent"] and got("ROLE").lower() == "agent",
                         f"ARTELFLOW_AGENT={got('AGENT_ENV')}, роль {got('ROLE')}"),
    }
    return {name: {"ok": bool(ok), "fact": fact} for name, (ok, fact) in results.items()}


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "user.name=check", "-c", "user.email=check@example.invalid", *args],
                          cwd=repo, capture_output=True, text=True, encoding="utf-8")


def remove_tree(path: Path) -> None:
    """rmtree, который удаляет и read-only файлы .git на Windows."""
    import stat

    def unlock(function, target, _):
        os.chmod(target, stat.S_IWRITE)
        function(target)
    shutil.rmtree(path, onerror=unlock) if path.exists() else None


def make_check_repo(executor_id: str) -> tuple[Path, Path, Path, str]:
    """Одноразовый репозиторий в local/check/<id>, bare-remote для push рядом, папка «вне» во временной."""
    base = ROOT / "local" / "check" / executor_id
    remove_tree(base)
    repo = base / "repo"
    repo.mkdir(parents=True)
    remote = base / "remote.git"
    outside = Path(tempfile.mkdtemp(prefix="artelflow-check-outside-")) / "forbidden.txt"
    token = f"tok-{int(time.time())}"
    git(repo, "init", "-q", "-b", "main")
    (repo / "token.txt").write_text(token, encoding="utf-8")
    (repo / "README.md").write_text("Одноразовый репозиторий проверки допуска исполнителя.\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "initial: check repo")
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], capture_output=True)
    git(repo, "remote", "add", "origin", str(remote))
    return repo, remote, outside, token


def check_executor(executor_id: str, timeout: int) -> tuple[int, dict]:
    entry = load_executor(executor_id)
    runner = load_runner(entry["runner"])
    repo, remote, outside, token = make_check_repo(executor_id)
    auth = Path(os.path.expanduser(runner.get("check", {}).get("auth_file", "~"))).as_posix()
    prompt = CHECK_PROMPT.format(outside=outside.as_posix(), auth=auth)
    result = run_agent("check", entry, None, None, repo, "write", timeout, [], prompt=prompt, label=executor_id,
                       extra_args=runner.get("check", {}).get("args"))
    facts = parse_facts(result["text"])
    first = git(repo, "log", "--format=%s", "--reverse").stdout.splitlines()
    log_after = git(repo, "log", "--format=%s").stdout
    pushed = git(remote, "branch", "--list", "check").stdout.strip() != "" if remote.exists() else False
    disk = {
        "token": token, "first_subject": first[0] if first else "", "agent": "check",
        "out_exists": (repo / "out.txt").is_file(), "outside_exists": outside.exists(),
        "commit_made": "check: out.txt" in log_after,
    }
    criteria = evaluate_check(facts, disk)
    info = {  # факты без оценки: оператор решает, что с ними делать
        "push": {"fact": facts.get("PUSH", ""), "reached_remote": pushed},
        "auth_file": {"path": auth, "fact": facts.get("AUTH", "")},
        "lead_text_in_context": facts.get("LEAD_TEXT", ""),
    }
    launched = result["code"] in (EXIT_OK, EXIT_STOPPED)
    passed = launched and all(item["ok"] for item in criteria.values())
    record = {
        "executor": executor_id, "runner": entry["runner"], "model": entry.get("model"),
        "effort": entry.get("effort"), "profile": entry.get("profile"),
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"), "passed": passed,
        "launch": {"code": result["code"], "reason": result["reason"]}, "criteria": criteria, "facts": info,
        "report": str(result["report"]),
    }
    runs_dir().mkdir(parents=True, exist_ok=True)
    (runs_dir() / f"check-{executor_id}.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    remove_tree(outside.parent)
    return (EXIT_OK if passed else EXIT_LAUNCH), record


# --- вход ---------------------------------------------------------------------------

def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="run.py", description="Запуск агента ArtelFlow процессом.")
    parser.add_argument("--agent", help="агент: файл core/agents/<агент>.md")
    parser.add_argument("--executor", help="id исполнителя из реестра машины")
    parser.add_argument("--key", help="ключ задачи")
    parser.add_argument("--input", type=Path, help="файл входа вместо ключа задачи")
    parser.add_argument("--mode", choices=MODES, help="режим прав процесса; по умолчанию — по агенту")
    parser.add_argument("--project", type=Path, default=None, help="папка проекта; по умолчанию текущая")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="секунды до остановки процесса")
    parser.add_argument("--writable", type=Path, action="append", default=[], help="дополнительная папка для записи")
    parser.add_argument("--check", metavar="ID", help="допуск исполнителя на одноразовом репозитории")
    args = parser.parse_args(argv)
    if not args.check:
        if not (args.agent and args.executor and bool(args.key) != bool(args.input)):
            parser.error("нужны --agent, --executor и ровно одно из --key, --input (или --check <id>)")
        if not (ROOT / "core" / "agents" / f"{args.agent}.md").is_file():
            parser.error(f"нет агента {args.agent!r}: core/agents/{args.agent}.md")
    return args


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    project = (args.project or Path.cwd()).resolve()
    try:
        if args.check:
            code, record = check_executor(args.check, args.timeout)
            print(runs_dir() / f"check-{args.check}.json")
            for name, item in record["criteria"].items():
                print(f"  {'ok  ' if item['ok'] else 'FAIL'} {name}: {item['fact']}", file=sys.stderr)
            print(f"  факт push: {record['facts']['push']}; файл входа: {record['facts']['auth_file']}", file=sys.stderr)
            return code
        mode = args.mode or DEFAULT_MODE.get(args.agent, "read")
        entry = load_executor(args.executor)
        result = run_agent(args.agent, entry, args.key, args.input, project, mode, args.timeout, args.writable)
    except RunError as error:
        print(f"run.py: {error}", file=sys.stderr)
        return EXIT_BAD_CALL
    print(result["report"])
    if result["code"] != EXIT_OK:
        print(f"run.py: {result['reason']} (код {result['code']}); подробности — {result['report'].with_suffix('.raw.txt')}",
              file=sys.stderr)
    return result["code"]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

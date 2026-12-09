#!/usr/bin/env python3
"""Реестр задач для нескольких агентов на разных ПК (см. AGENT_TEAM_PROMPT.md §6.7).

Механизм: отдельная git-ветка ``claims`` + атомарный claim через push
(compare-and-swap). Только стандартная библиотека. Работает поверх обычного
git, не требует ``gh`` и не трогает рабочее дерево агента (использует git
plumbing и временный индекс).

Коды возврата: 0 — успех; 2 — ``held_by_other`` (задача занята, не брать);
1 — ошибка.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

TS_FMT = "%Y-%m-%dT%H:%M:%SZ"
DEFAULT_REMOTE = "origin"
DEFAULT_BRANCH = "claims"
DEFAULT_DIR = "claims"
DEFAULT_TTL = 1800
MAX_RETRY = 5

RC_OK = 0
RC_ERROR = 1
RC_HELD = 2


# --- чистые функции (тестируются без git) ----------------------------------

def now_utc() -> str:
    return datetime.now(timezone.utc).strftime(TS_FMT)


def parse_ts(value: str) -> datetime:
    return datetime.strptime(value, TS_FMT).replace(tzinfo=timezone.utc)


def build_claim(task_id, owner, pc_id, branch, ttl_seconds, note="", now=None,
                head=None, head_branch=None, progress="", prev_owners=None):
    now = now or now_utc()
    return {
        "task_id": task_id,
        "owner": owner,
        "pc_id": pc_id,
        "branch": branch,
        "started_at": now,
        "heartbeat_at": now,
        "ttl_seconds": int(ttl_seconds),
        "head": head,
        "head_branch": head_branch,
        "progress": progress,
        "prev_owners": list(prev_owners or []),
        "note": note,
    }


def carry_over(new_claim, existing):
    """Перенести преемственность: предшественник(и) + последний checkpoint."""
    if not existing:
        return new_claim
    prev = list(existing.get("prev_owners") or [])
    old_owner = existing.get("owner")
    if old_owner and old_owner != new_claim.get("owner"):
        prev.append(old_owner)
    new_claim["prev_owners"] = prev
    if existing.get("head"):
        new_claim["head"] = existing["head"]
        new_claim["head_branch"] = existing.get("head_branch") or existing.get("branch")
    if existing.get("progress"):
        new_claim["progress"] = existing["progress"]
    return new_claim


def is_expired(claim, now=None, default_ttl=DEFAULT_TTL) -> bool:
    when = parse_ts(now) if isinstance(now, str) else (now or datetime.now(timezone.utc))
    stamp = claim.get("heartbeat_at") or claim.get("started_at")
    if not stamp:
        return True
    raw = claim.get("ttl_seconds")
    try:
        ttl = default_ttl if raw is None else int(raw)
    except (ValueError, TypeError):
        return True
    if ttl <= 0:
        return True
    try:
        return (when - parse_ts(stamp)).total_seconds() > ttl
    except (ValueError, TypeError):
        return True


def decide(existing, owner, now=None, force=False) -> str:
    """'free' | 'held_by_self' | 'held_by_other' для запроса владельца ``owner``."""
    if not existing:
        return "free"
    if existing.get("owner") == owner:
        return "held_by_self"
    if force:
        return "free"
    if is_expired(existing, now):
        return "free"
    return "held_by_other"


def parse_claims(files: dict) -> list:
    """files: {name: text}. Вернуть валидные claim-словари (без ``_``-шаблонов)."""
    out = []
    for name, text in files.items():
        base = name.rsplit("/", 1)[-1]
        if not base.endswith(".json") or base.startswith("_"):
            continue
        try:
            data = json.loads(text)
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict):
            out.append(data)
    return out


# --- git-слой ---------------------------------------------------------------

class GitError(RuntimeError):
    pass


def _identity_env() -> dict:
    env = dict(os.environ)
    name = env.get("TEDDY_AGENT_NAME", "teddy-agent")
    mail = env.get("TEDDY_AGENT_EMAIL", "teddy-agent@localhost")
    env.setdefault("GIT_AUTHOR_NAME", name)
    env.setdefault("GIT_AUTHOR_EMAIL", mail)
    env.setdefault("GIT_COMMITTER_NAME", env["GIT_AUTHOR_NAME"])
    env.setdefault("GIT_COMMITTER_EMAIL", env["GIT_AUTHOR_EMAIL"])
    return env


def git(args, cwd, env=None, input_text=None, check=True):
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env or _identity_env(),
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} -> rc={proc.returncode}: {proc.stderr.strip()}")
    return proc


def repo_root(cwd):
    return git(["rev-parse", "--show-toplevel"], cwd).stdout.strip()


def remote_ref(remote, branch):
    return f"refs/remotes/{remote}/{branch}"


def ref_sha(cwd, ref):
    proc = git(["rev-parse", "--verify", "--quiet", ref], cwd, check=False)
    return proc.stdout.strip() or None


def fetch(cwd, remote, branch):
    """Обновить remote-ref. Вернуть sha ветки или None, если ветки нет.

    Сетевые и прочие сбои (кроме «ветки нет») поднимают ``GitError`` — чтобы
    вызывающий код не работал по устаревшему remote-ref (см. §6.7, P0-1).
    """
    proc = git(["fetch", "--quiet", remote, branch], cwd, check=False)
    if proc.returncode != 0:
        err = proc.stderr.strip()
        low = err.lower()
        if "couldn't find remote ref" in low or "could not find remote ref" in low:
            return None
        raise GitError(f"git fetch {remote} {branch} -> rc={proc.returncode}: {err}")
    return ref_sha(cwd, remote_ref(remote, branch))


def read_file(cwd, ref, path):
    proc = git(["show", f"{ref}:{path}"], cwd, check=False)
    return proc.stdout if proc.returncode == 0 else None


def list_files(cwd, ref):
    proc = git(["ls-tree", "-r", "--name-only", ref], cwd, check=False)
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def current_ref(cwd):
    """(branch, sha) текущей рабочей копии — для checkpoint. ('', '') если нет."""
    branch = git(["rev-parse", "--abbrev-ref", "HEAD"], cwd, check=False).stdout.strip()
    sha = git(["rev-parse", "HEAD"], cwd, check=False).stdout.strip()
    if branch == "HEAD":  # detached
        branch = ""
    return branch, sha


def commit_with_change(cwd, base_commit, add=None, remove=None, message=""):
    """Построить новый коммит поверх base_commit; вернуть его sha.

    base_commit = None -> коммит без родителя (инициализация ветки).
    add = {path: text}; remove = [path].
    """
    add = add or {}
    remove = remove or []
    fd, index_path = tempfile.mkstemp(prefix="teddy_claims_index_")
    os.close(fd)
    env = _identity_env()
    env["GIT_INDEX_FILE"] = index_path
    try:
        if base_commit:
            git(["read-tree", f"{base_commit}^{{tree}}"], cwd, env=env)
        else:
            git(["read-tree", "--empty"], cwd, env=env)
        for path, text in add.items():
            blob = git(["hash-object", "-w", "--stdin"], cwd, env=env,
                       input_text=text).stdout.strip()
            git(["update-index", "--add", "--cacheinfo", f"100644,{blob},{path}"],
                cwd, env=env)
        for path in remove:
            git(["update-index", "--force-remove", path], cwd, env=env, check=False)
        tree = git(["write-tree"], cwd, env=env).stdout.strip()
        args = ["commit-tree", tree, "-m", message]
        if base_commit:
            args += ["-p", base_commit]
        return git(args, cwd, env=env).stdout.strip()
    finally:
        try:
            os.remove(index_path)
        except OSError:
            pass


def push(cwd, remote, branch, commit):
    proc = git(["push", remote, f"{commit}:refs/heads/{branch}"], cwd, check=False)
    return proc.returncode == 0, proc.stderr.strip()


def _is_contention(err: str) -> bool:
    """Отказ push из-за гонки (non-fast-forward), а не сетевой/прочей ошибки.

    Классифицировать важно: только гонку ретраим и трактуем как «занято»;
    сетевой сбой должен быть честной ошибкой, а не «HELD_BY_OTHER» (P0-1).
    """
    e = (err or "").lower()
    return ("non-fast-forward" in e or "fetch first" in e
            or "[rejected]" in e or "failed to push some refs" in e)


# --- операции ---------------------------------------------------------------

def _valid_task_id(task_id):
    """poka-yoke: task-id не должен быть путём (иначе запись ушла бы мимо claims/)."""
    return (isinstance(task_id, str) and bool(task_id) and task_id not in (".", "..")
            and "/" not in task_id and "\\" not in task_id
            and not task_id.startswith("_"))


def _claim_path(config, task_id):
    if not _valid_task_id(task_id):
        raise ValueError(f"недопустимый task-id: {task_id!r}")
    return f"{config['dir']}/{task_id}.json"


def _config(args):
    return {
        "remote": args.remote,
        "branch": args.branch,
        "dir": args.dir,
    }


def op_init(args):
    cwd = repo_root(os.getcwd())
    cfg = _config(args)
    ref = remote_ref(cfg["remote"], cfg["branch"])
    base = fetch(cwd, cfg["remote"], cfg["branch"])
    if base or ref_sha(cwd, ref):
        print(f"Ветка {cfg['branch']} уже существует.")
        return RC_OK
    new = commit_with_change(cwd, None, message=f"init: {cfg['branch']} registry")
    ok, err = push(cwd, cfg["remote"], cfg["branch"], new)
    if ok:
        print(f"Ветка {cfg['branch']} создана.")
        return RC_OK
    if _is_contention(err):
        # гонка двух init — ветку уже создал другой ПК, это не ошибка
        print(f"Ветка {cfg['branch']} уже существует.")
        return RC_OK
    print(f"Не удалось создать ветку: {err}", file=sys.stderr)
    return RC_ERROR


def _print_resume(claim):
    br = claim.get("branch")
    print("RESUME:")
    if br:
        print(f"  git fetch origin {br}")
        print(f"  git checkout -B {br} origin/{br}")
    if claim.get("head"):
        print(f"  # последний checkpoint: {claim['head']}")
    if claim.get("progress"):
        print(f"  # что уже сделано: {claim['progress']}")


def op_claim(args):
    return _claim_like(args, force=False)


def op_takeover(args):
    return _claim_like(args, force=getattr(args, "force", False))


def _claim_like(args, force):
    cwd = repo_root(os.getcwd())
    cfg = _config(args)
    path = _claim_path(cfg, args.task)
    for _ in range(MAX_RETRY):
        base = fetch(cwd, cfg["remote"], cfg["branch"])
        existing = None
        if base:
            raw = read_file(cwd, remote_ref(cfg["remote"], cfg["branch"]), path)
            if raw:
                existing = _safe_json(raw)
        if decide(existing, args.owner, force=force) == "held_by_other":
            print(f"HELD_BY_OTHER {args.task}: {existing.get('owner')}")
            return RC_HELD
        default_branch = (existing or {}).get("branch") or f"agent/{args.owner}/{args.task}"
        branch_name = args.branch_name or default_branch
        claim = build_claim(
            args.task, args.owner, args.pc_id or args.owner,
            branch_name, args.ttl, args.note,
        )
        carry_over(claim, existing)
        new = commit_with_change(
            cwd, base, add={path: json.dumps(claim, ensure_ascii=False, indent=2) + "\n"},
            message=f"{'takeover' if existing else 'claim'} {args.task} by {args.owner}",
        )
        ok, err = push(cwd, cfg["remote"], cfg["branch"], new)
        if ok:
            verb = "TAKEN_OVER" if existing else "CLAIMED"
            print(f"{verb} {args.task} by {args.owner}")
            _print_resume(claim)
            return RC_OK
        if not _is_contention(err):
            print(f"Ошибка push: {err}", file=sys.stderr)
            return RC_ERROR
    print(f"CONTENDED {args.task}: не удалось взять за {MAX_RETRY} попыток", file=sys.stderr)
    return RC_HELD


def _mutate_owned(args, mutate, message):
    cwd = repo_root(os.getcwd())
    cfg = _config(args)
    path = _claim_path(cfg, args.task)
    ref = remote_ref(cfg["remote"], cfg["branch"])
    for _ in range(MAX_RETRY):
        base = fetch(cwd, cfg["remote"], cfg["branch"])
        if not base:
            print(f"Нет ветки {cfg['branch']}", file=sys.stderr)
            return RC_ERROR
        raw = read_file(cwd, ref, path)
        if not raw:
            print(f"Задача {args.task} не найдена", file=sys.stderr)
            return RC_ERROR
        data = _safe_json(raw)
        if data is None:
            print(f"Запись {args.task} повреждена — обнови вручную", file=sys.stderr)
            return RC_ERROR
        if data.get("owner") != args.owner:
            print(f"Задача {args.task} принадлежит {data.get('owner')}", file=sys.stderr)
            return RC_ERROR
        add, remove = mutate(data)
        new = commit_with_change(cwd, base, add=add, remove=remove, message=message)
        ok, err = push(cwd, cfg["remote"], cfg["branch"], new)
        if ok:
            return RC_OK
        if not _is_contention(err):
            print(f"Ошибка push: {err}", file=sys.stderr)
            return RC_ERROR
    print(f"CONTENDED {args.task}", file=sys.stderr)
    return RC_ERROR


def op_heartbeat(args):
    cwd = repo_root(os.getcwd())
    branch, sha = current_ref(cwd)
    # Чекпоинт полезен только если коммит достижим на remote (иначе перехватчик
    # не найдёт head). Проверяем достижимость и предупреждаем (P0-2).
    reachable = False
    if sha and branch:
        pf = git(["fetch", "--quiet", args.remote, branch], cwd, check=False)
        if pf.returncode == 0:
            anc = git(["merge-base", "--is-ancestor", sha, f"{args.remote}/{branch}"],
                      cwd, check=False)
            reachable = anc.returncode == 0
    if sha and not reachable:
        print("ПРЕДУПРЕЖДЕНИЕ: HEAD не найден на remote-ветке — запуши ветку, "
              "иначе чекпоинт не поможет перехвату.", file=sys.stderr)

    def mutate(data):
        data["heartbeat_at"] = now_utc()
        if sha and reachable:
            data["head"] = sha
            data["head_branch"] = branch
        if getattr(args, "progress", None):
            data["progress"] = args.progress
        return {_claim_path(_config(args), args.task):
                json.dumps(data, ensure_ascii=False, indent=2) + "\n"}, []

    rc = _mutate_owned(args, mutate, f"heartbeat {args.task} by {args.owner}")
    if rc == RC_OK:
        print(f"HEARTBEAT {args.task} head={sha if reachable else '-'}")
    return rc


def op_release(args):
    def mutate(_data):
        return {}, [_claim_path(_config(args), args.task)]

    rc = _mutate_owned(args, mutate, f"release {args.task} by {args.owner}")
    if rc == RC_OK:
        print(f"RELEASED {args.task}")
    return rc


def op_status(args):
    cwd = repo_root(os.getcwd())
    cfg = _config(args)
    ref = remote_ref(cfg["remote"], cfg["branch"])
    fetch(cwd, cfg["remote"], cfg["branch"])
    raw = read_file(cwd, ref, _claim_path(cfg, args.task))
    if not raw:
        print(f"{args.task}: свободна")
        return RC_OK
    data = _safe_json(raw)
    if data is None:
        print(f"{args.task}: запись повреждена", file=sys.stderr)
        return RC_ERROR
    state = "просрочена" if is_expired(data) else "занята"
    print(f"{args.task}: {state} — owner={data.get('owner')} "
          f"heartbeat={data.get('heartbeat_at')} ttl={data.get('ttl_seconds')}")
    if data.get("branch"):
        print(f"  branch={data['branch']} head={data.get('head') or '-'}")
    if data.get("prev_owners"):
        print(f"  prev_owners={data['prev_owners']}")
    if data.get("progress"):
        print(f"  progress: {data['progress']}")
    return RC_OK


def op_list(args):
    cwd = repo_root(os.getcwd())
    cfg = _config(args)
    ref = remote_ref(cfg["remote"], cfg["branch"])
    fetch(cwd, cfg["remote"], cfg["branch"])
    names = [n for n in list_files(cwd, ref) if n.startswith(cfg["dir"] + "/")]
    files = {n: (read_file(cwd, ref, n) or "") for n in names}
    claims = parse_claims(files)
    if not claims:
        print("Реестр пуст.")
        return RC_OK
    for c in sorted(claims, key=lambda x: x.get("task_id", "")):
        flag = " [просрочена]" if is_expired(c) else ""
        extra = ""
        if isinstance(c.get("head"), str):
            extra = f" head={c['head'][:8]}"
        if c.get("progress"):
            extra += f" «{c['progress']}»"
        print(f"- {c.get('task_id')}: owner={c.get('owner')} "
              f"heartbeat={c.get('heartbeat_at')}{flag}{extra}")
    return RC_OK


def op_reap(args):
    cwd = repo_root(os.getcwd())
    cfg = _config(args)
    ref = remote_ref(cfg["remote"], cfg["branch"])
    for _ in range(MAX_RETRY):
        base = fetch(cwd, cfg["remote"], cfg["branch"])
        if not base:
            print("Реестр пуст.")
            return RC_OK
        names = [n for n in list_files(cwd, ref) if n.startswith(cfg["dir"] + "/")]
        stale = []
        for name in names:
            data = _safe_json(read_file(cwd, ref, name) or "")
            ttl = args.ttl if args.ttl is not None else DEFAULT_TTL
            if data and is_expired(data, default_ttl=ttl):
                stale.append(name)
        if not stale:
            print("Просроченных лиз нет.")
            return RC_OK
        new = commit_with_change(cwd, base, remove=stale,
                                 message=f"reap {len(stale)} expired claim(s)")
        ok, err = push(cwd, cfg["remote"], cfg["branch"], new)
        if ok:
            print(f"Снято просроченных: {len(stale)}")
            return RC_OK
        if not _is_contention(err):
            print(f"Ошибка push: {err}", file=sys.stderr)
            return RC_ERROR
    print("CONTENDED reap", file=sys.stderr)
    return RC_ERROR


def _safe_json(text):
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except (ValueError, TypeError):
        return None


# --- CLI --------------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(prog="claim.py", description="Реестр задач агентов (git push-CAS)")
    p.add_argument("--remote", default=os.environ.get("TEDDY_CLAIMS_REMOTE", DEFAULT_REMOTE))
    p.add_argument("--branch", default=os.environ.get("TEDDY_CLAIMS_BRANCH", DEFAULT_BRANCH))
    p.add_argument("--dir", default=os.environ.get("TEDDY_CLAIMS_DIR", DEFAULT_DIR))
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init")

    c = sub.add_parser("claim")
    c.add_argument("task")
    c.add_argument("--owner", required=True)
    c.add_argument("--pc-id", dest="pc_id", default=None)
    c.add_argument("--branch-name", dest="branch_name", default=None)
    c.add_argument("--ttl", type=int, default=DEFAULT_TTL)
    c.add_argument("--note", default="")

    t = sub.add_parser("takeover")
    t.add_argument("task")
    t.add_argument("--owner", required=True)
    t.add_argument("--pc-id", dest="pc_id", default=None)
    t.add_argument("--branch-name", dest="branch_name", default=None)
    t.add_argument("--ttl", type=int, default=DEFAULT_TTL)
    t.add_argument("--note", default="")
    t.add_argument("--force", action="store_true",
                   help="перехватить даже активную (не истёкшую) лизу")

    hb = sub.add_parser("heartbeat")
    hb.add_argument("task")
    hb.add_argument("--owner", required=True)
    hb.add_argument("--progress", default=None, help="короткая заметка о прогрессе")

    for name in ("release", "status"):
        s = sub.add_parser(name)
        s.add_argument("task")
        s.add_argument("--owner", required=(name != "status"))

    sub.add_parser("list")
    r = sub.add_parser("reap")
    r.add_argument("--ttl", type=int, default=None)
    return p


HANDLERS = {
    "init": op_init,
    "claim": op_claim,
    "takeover": op_takeover,
    "heartbeat": op_heartbeat,
    "release": op_release,
    "status": op_status,
    "list": op_list,
    "reap": op_reap,
}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    try:
        return HANDLERS[args.cmd](args)
    except GitError as exc:
        print(f"Ошибка git: {exc}", file=sys.stderr)
        return RC_ERROR
    except ValueError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return RC_ERROR


if __name__ == "__main__":
    raise SystemExit(main())

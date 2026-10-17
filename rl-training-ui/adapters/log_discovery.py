"""Bounded, dependency-free discovery. Never writes to training directories."""
import ast
import hashlib
import json
import os
import re
from collections import deque
from itertools import islice
from pathlib import Path

LIMITS = {"runs": 200, "directories": 3000, "depth": 4, "entries_per_directory": 2048}


def event_log_storage(directory, entries=None):
    unknown = {'log_size_bytes': None, 'log_file_count': None}
    try:
        if entries is None:
            with os.scandir(directory) as iterator:
                entries = list(islice(iterator, LIMITS['entries_per_directory'] + 1))
        if len(entries) > LIMITS['entries_per_directory']:
            return unknown
        sizes = [entry.stat(follow_symlinks=False).st_size for entry in entries
                 if entry.name.startswith('events.out.tfevents') and entry.is_file(follow_symlinks=False)]
        return {'log_size_bytes': sum(sizes), 'log_file_count': len(sizes)}
    except OSError:
        return unknown


def identity(path):
    return "run-" + hashlib.sha256(str(Path(path).resolve()).encode()).hexdigest()[:12]


def agent_summary(path):
    result = {}
    try:
        if path.stat().st_size > 1024 * 1024:
            return result
        for line in path.read_text().splitlines():
            if line.startswith((" ", "\t", "#")) or ":" not in line:
                continue
            key, raw = line.split(":", 1)
            if key not in ("run_name", "experiment_name"):
                continue
            value = raw.strip()
            if value.startswith(("'", '"')):
                try:
                    value = ast.literal_eval(value)
                except (ValueError, SyntaxError):
                    continue
            else:
                value = value.split(" #", 1)[0].strip()
            if isinstance(value, str) and value and len(value) <= 200:
                result[key] = value
    except (OSError, UnicodeError):
        pass
    return result


def describe(directory):
    directory = Path(directory).resolve()
    try:
        with os.scandir(directory) as entries:
            children = list(islice(entries, LIMITS["entries_per_directory"] + 1))
        names = [x.name for x in children[:LIMITS["entries_per_directory"]] if x.is_file(follow_symlinks=False)]
        metrics = any(x.startswith("events.out.tfevents") for x in names)
        checkpoints = [x for x in names if x.startswith("model_") and x.endswith(".pt")]
        agent = directory / "params/agent.yaml"
        manifest_file = directory / "manifest.json"
        manifest, warnings = {}, []
        if manifest_file.is_file():
            try:
                if manifest_file.stat().st_size > 1024 * 1024:
                    raise ValueError("manifest 超过 1 MB")
                manifest = json.loads(manifest_file.read_text())
                if not isinstance(manifest, dict):
                    raise ValueError("manifest 需要为对象")
            except (ValueError, OSError, UnicodeError) as error:
                manifest = {}
                warnings.append("manifest 无法读取：" + str(error)[:120])
        if not (metrics or checkpoints or agent.is_file() or manifest.get("task_id")):
            return None, children, len(children) > LIMITS["entries_per_directory"]
        summary = agent_summary(agent) if agent.is_file() else {}
        task = manifest.get("task_id")
        policy = manifest.get("policy_name") or summary.get("run_name")
        task = task if isinstance(task, str) and task else None
        policy = policy if isinstance(policy, str) and policy else None
        state = manifest.get("run_state", "unknown")
        if state not in ("unknown", "starting", "running", "completed", "failed", "stopped"):
            state = "unknown"
        manifest_id = manifest.get("run_id")
        stable_id = manifest_id if isinstance(manifest_id, str) and re.fullmatch(r"run-[a-f0-9]{32}", manifest_id) else identity(directory)
        run = {"run_id": stable_id, "task_id": task,
               "task_id_source": "manifest" if task else "unknown",
               "title": policy or directory.name, "policy_name": policy,
               "source": "tensorboard", "run_state": state, "run_path": str(directory),
               "baseline": False, "has_metrics": metrics, "checkpoint_count": len(checkpoints),
               "experiment_name": manifest.get("experiment_name") or summary.get("experiment_name"),
               "manifest_run_id": manifest.get("run_id"), "warnings": warnings,
               "last_modified": directory.stat().st_mtime}
        run.update(event_log_storage(directory, children))
        return run, children, len(children) > LIMITS["entries_per_directory"]
    except OSError:
        return None, [], False


def discover(roots, imported_paths=()):
    runs, seen, warnings = {}, set(), []
    queue = deque()
    for raw in roots:
        root = Path(raw).resolve()
        if root.is_dir():
            queue.append((root, root, 0))
        else:
            warnings.append("日志目录暂不可用：" + str(root))
    def remember(run):
        existing = runs.get(run['run_id'])
        if existing and existing['run_path'] != run['run_path']:
            existing.setdefault('alternate_paths', []).append(run['run_path'])
            warnings.append('相同运行 ID 只计一次：' + run['run_path'])
            if existing['task_id'] != run['task_id']:
                existing['task_id'] = None
                existing['task_id_source'] = 'unknown'
                message = '运行 ID 重复且任务归属冲突，请核对 manifest：' + run['run_id']
                existing['warnings'].append(message)
                warnings.append(message)
        else:
            runs[run['run_id']] = run

    checked = 0
    while queue and checked < LIMITS["directories"] and len(runs) < LIMITS["runs"]:
        directory, root, depth = queue.popleft()
        real = directory.resolve()
        if real in seen or (real != root and root not in real.parents):
            continue
        seen.add(real)
        checked += 1
        run, children, truncated = describe(real)
        if truncated:
            warnings.append("目录条目达到扫描上限：" + str(real))
        if run:
            remember(run)
        elif depth < LIMITS["depth"]:
            for child in children[:LIMITS["entries_per_directory"]]:
                if child.is_dir(follow_symlinks=False):
                    queue.append((Path(child.path), root, depth + 1))
    if queue:
        warnings.append("扫描达到数量上限；请缩小日志根目录或手动导入具体记录。")
    for raw in imported_paths:
        run, _, _ = describe(raw)
        if run:
            remember(run)
        else:
            warnings.append("登记的记录目录暂不可用：" + str(raw))
    return {"runs": sorted(runs.values(), key=lambda r: r["last_modified"], reverse=True),
            "warnings": warnings, "checked_directories": checked, "limits": dict(LIMITS)}

"""Find, import and create workbench modules listed in modules.json.

Each module lives in its own repository; the loader only adds that repository's
folder to sys.path and calls its factory.  A module that cannot be imported or
fails the contract becomes a FailedModule: its pages still appear, explain what
went wrong and offer to start the original application in its own window.
"""
from __future__ import annotations

import importlib
import json
import logging
import os
import subprocess
import sys
import traceback
from pathlib import Path

from . import CONTRACT, PACKAGE_DIR, REPO_ROOT
from .contract import validate_module

LOG = logging.getLogger("workbench.loader")


def read_manifest(path=None):
    path = Path(path or PACKAGE_DIR / "modules.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("contract") != CONTRACT:
        raise ValueError(f"modules.json 协议版本 {data.get('contract')}，外壳需要 {CONTRACT}")
    return data["modules"]


def standalone_command(spec, root=REPO_ROOT):
    """(argv, cwd) that starts the module's own application, or None."""
    info = spec.get("standalone")
    if not info:
        return None
    cwd = (Path(root) / info.get("cwd", spec.get("path", "."))).resolve()
    module_root = (Path(root) / spec.get("path", ".")).resolve()
    python = sys.executable
    for candidate in info.get("python", []):
        for base in (module_root, Path(root)):
            path = base / candidate
            if path.is_file():
                python = str(path)
                break
        else:
            continue
        break
    return [python, *info.get("args", [])], str(cwd)


def launch_standalone(spec, root=REPO_ROOT):
    command = standalone_command(spec, root)
    if command is None:
        raise RuntimeError("该模块没有登记独立启动方式")
    argv, cwd = command
    kwargs = {"cwd": cwd, "close_fds": True}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(argv, **kwargs)
    return argv


class ModuleRecord:
    """A loaded (or failed) module with exception-safe calls into it."""

    def __init__(self, spec, module, error=None):
        self.spec = spec
        self.id = spec["id"]
        self.title = getattr(module, "title", spec.get("title", self.id))
        self.module = module
        self.error = error
        self._reported = set()

    @property
    def ok(self):
        return self.error is None

    def call(self, name, *args, default=None):
        function = getattr(self.module, name, None)
        if not callable(function):
            return default
        try:
            return function(*args)
        except Exception:               # one module's bug must not stop the shell
            if name not in self._reported:
                self._reported.add(name)
                LOG.exception("module %s: %s() failed", self.id, name)
            return default

    def accepts(self):
        return set(self.call("accepts", default=()) or ())


class ModuleLoader:
    def __init__(self, host, manifest=None, root=REPO_ROOT):
        self.host = host
        self.root = Path(root)
        self.manifest = manifest

    def load_all(self, only=None):
        records = []
        for spec in read_manifest(self.manifest):
            if only and spec["id"] not in only:
                continue
            records.append(self.load(spec))
        return records

    def load(self, spec):
        folder = str((self.root / spec.get("path", ".")).resolve())
        if folder not in sys.path:
            sys.path.insert(0, folder)
        try:
            module_code = importlib.import_module(spec["import"])
            factory = getattr(module_code, spec.get("factory", "create_module"))
            module = factory(self.host)
            problems = validate_module(module)
            if problems:
                raise RuntimeError("；".join(problems))
            return ModuleRecord(spec, module)
        except BaseException as exc:    # includes SystemExit from a module's argument parser
            if isinstance(exc, KeyboardInterrupt):
                raise
            detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            LOG.error("module %s failed to load:\n%s", spec.get("id"), detail)
            return ModuleRecord(spec, FailedModule(spec, f"{type(exc).__name__}: {exc}", detail, self.host),
                                error=str(exc))


class FailedModule:
    """Stand-in that keeps the module's pages visible and explains the failure."""
    contract = CONTRACT

    def __init__(self, spec, message, detail, host):
        self.id = spec["id"]
        self.title = spec.get("title", self.id)
        self._spec, self._message, self._detail, self._host = spec, message, detail, host
        self._widget = None

    def pages(self):
        return [dict(page) for page in self._spec.get("pages", [])]

    def stages(self):
        return [dict(stage) for stage in self._spec.get("stages", [])]

    def widget(self, _key):
        if self._widget is None:
            from .placeholder import ModuleErrorPage
            self._widget = ModuleErrorPage(self._spec, self._message, self._detail, self._host)
        return self._widget

    def activate(self, _key, _target):
        pass

    def summary(self):
        stages = {}
        for stage in self._spec.get("stages", []):
            metric = dict(stage.get("metric") or {})
            metric.update({"value": "—", "unit": "", "caption": "查看原因"})
            stages[stage["key"]] = {"state": "blocked", "headline": "模块未载入", "metric": metric}
        return {"stages": stages, "status": [{"key": self.id, "text": f"{self.title} · 未载入", "level": "error"}]}

    def apply_theme(self, _mode, _tokens):
        pass

    def shutdown(self):
        pass

"""Optional single-task read acceptance contract. Never grants access or generates text."""

import hashlib
import os
from collections.abc import Iterator
from contextlib import contextmanager, ExitStack
import time
from typing import Any

from . import project_inspection as projects
from .agent_bridge import TOOL_NAME
from .config import Settings
from .workspace import locate, _directory_guard
from .contracts import BrokerError

READ = "project.read.v1"
Row = dict[str, Any]


def require(valid: bool, code: str = "read_revoked") -> None:
    if not valid:
        raise BrokerError(code, "Read evidence contract was not satisfied.", 403)


class ReadFence:
    """Bound to one isolated broker, fixture snapshot, session and exact request."""

    def __init__(
        self,
        settings: Settings,
        session: str,
        request: str,
        content: str,
        files: dict[str, str],
        answer: str,
    ):
        require(bool(answer.strip()))
        self.files = files.copy()
        self.answer = answer
        self._bind(settings, session, request, content, list(files))

    def _bind(
        self, settings: Settings, session: str, request: str, content: str, paths: list[str]
    ) -> None:
        self.settings = settings
        root = settings.workspace_root
        require(root is not None)
        assert root is not None
        self.scope = projects.identity(root)
        self.versions = {p: self.version(p) for p in paths}
        self.session, self.request, self.content = session, request, content
        self.expires = time.monotonic() + 150
        self.binding: tuple[str, str, str] | None = None
        self.receipts: list[Row] = []
        self.shadow: list[str] = []
        self.proposal = ""
        self.failed = False
        self.inventory_count = 0
        self.proposals: list[Row] = []

    @contextmanager
    def pin(self) -> Iterator[None]:
        # Windows only. Pin the authorized leaf and its ancestors across the
        # entire queue, asynchronous operation and synchronous delivery.
        require(os.name == "nt")
        with ExitStack() as locks:
            root = projects.checked_root(self.settings, self.scope)
            for path, version in self.versions.items():
                locks.enter_context(_directory_guard(locate(root, path), pin_file=True))
                require(self.version(path) == version, "read_stale")
            yield

    def version(self, path: str) -> tuple[int, ...]:
        root = projects.checked_root(self.settings, self.scope)
        try:
            info = locate(root, path).stat()
        except OSError as err:
            raise BrokerError("read_stale", "Resource version unavailable.", 403) from err
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns

    def start(self, t: Row, attempt: str, manifest: str) -> None:
        require(self.binding is None)
        self.binding = t["task_id"], attempt, manifest
        self.active(t, attempt, manifest)

    def active(self, t: Row, attempt: str, manifest: str) -> None:
        require(
            self.binding == (t["task_id"], attempt, manifest)
            and time.monotonic() < self.expires
            and t["status"] == "running"
            and t["session_id"] == self.session
            and t["request_id"] == self.request
            and t["input"]["content"] == self.content
            and t["input"]["allowed_capabilities"] == [READ]
        )
        for path, version in self.versions.items():
            require(self.version(path) == version, "read_stale")

    def inventory(self, body: Row) -> None:
        tools = body.get("tools")
        require(
            isinstance(tools, list)
            and len(tools) == 1
            and isinstance(tools[0], dict)
            and tools[0].get("type") == "function"
            and isinstance(tools[0].get("function"), dict)
            and tools[0]["function"].get("name") == TOOL_NAME,
            "read_inventory",
        )
        self.inventory_count += 1

    def check(self, t: Row, attempt: str, manifest: str, args: Row, call: str) -> None:
        self.active(t, attempt, manifest)
        require(bool(call) and not any(x["call"] == call for x in self.receipts))
        require(
            args.get("scope_id") == self.scope
            and isinstance(args.get("path"), str)
            and args["path"] in self.versions
            and args.get("start_line", 1) == 1
            and set(args) <= {"scope_id", "path", "start_line", "lines"},
            "read_scope",
        )

    def observe(
        self, t: Row, attempt: str, manifest: str, args: Row, call: str, result: Row
    ) -> None:
        self.check(t, attempt, manifest, args, call)
        path = args["path"]
        raw = self.files[path]
        sha = hashlib.sha256(raw.encode()).hexdigest()
        require(
            result
            == dict(
                path=path,
                scope_id=self.scope,
                text=raw.rstrip("\n"),
                sha256=sha,
                start_line=1,
                end_line=len(raw.splitlines()),
                truncated=False,
                source_trust="untrusted-data",
            )
            and result["truncated"] is False
            and type(result["start_line"]) is int
            and type(result["end_line"]) is int,
            "read_provenance",
        )
        repeated = any(x["path"] == path for x in self.receipts)
        self.shadow.append("repeat_same_version" if repeated else "continue")
        self.receipts.append(
            dict(
                path=path,
                call=call,
                sha256=sha,
                scope=self.scope,
                version=self.versions[path],
                trust=result["source_trust"],
            )
        )

    def finish(self, t: Row, attempt: str, manifest: str, text: str) -> None:
        require(not self.failed)
        self.proposal = text
        self.active(t, attempt, manifest)
        require(
            {x["path"] for x in self.receipts} == set(self.files) and text.strip() == self.answer,
            "unsupported_answer",
        )

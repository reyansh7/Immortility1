"""Personal memory v1 (M2/P3). One authority: the broker's existing SQLite database.

Additive tables only (``memory_items`` + ``memory_items_fts``); ``PRAGMA user_version`` is
not changed, so an older broker opening the same file ignores them. The tables are created
only when memory v1 is enabled (``memory-v1.json`` in the data dir), so a data directory
that never opted in is never modified.

Categories
  working     short-lived session context (expires)
  episodic    what happened: verified task receipts, with the task as provenance
  semantic    durable facts about the user's world / projects
  procedural  how the user wants things done (workflows, steps)
  profile     the user: name, preferences, style

Write gating (the broker decides, never the content):
  * ``user``     – the user's own words or an explicit UI action → active.
  * ``verified`` – broker-verified receipts (tool results it checked) → active, episodic only.
  * ``inferred`` – model-proposed → durable categories go to ``pending`` until the user confirms.
  * ``external`` – web pages, files, screen text, tool output → never active in a durable
    category; stored ``quarantined`` if it looks like an instruction, else ``pending``.
Only ``active`` rows are ever recalled into a prompt, and always labelled as data.

Retrieval is hybrid: FTS5 (porter stemming, bm25) fused with recency, confidence, category
weight and project match. When the optional local embedder is enabled (D23,
``memory-embeddings.json``) a cosine similarity from a loopback-only Ollama embedding model is
fused in too, so paraphrases without shared words are found; without it, or whenever it fails,
retrieval is exactly the lexical v1 path. Vectors exist only for active rows and are removed
with the row's content on delete/supersede.
"""

from __future__ import annotations

import builtins
import contextlib
import json
import math
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from .contracts import BrokerError, uid
from . import memory_embed
from .memory import redact

CATEGORIES = ("working", "episodic", "semantic", "procedural", "profile")
DURABLE = {"semantic", "procedural", "profile"}
SOURCES = ("user", "verified", "inferred", "external")
STATUSES = ("active", "pending", "superseded", "deleted", "quarantined")
TRUST_RANK = {"external": 0, "inferred": 1, "verified": 2, "user": 3}
CATEGORY_WEIGHT = {
    "profile": 1.0,
    "procedural": 0.9,
    "semantic": 0.85,
    "episodic": 0.6,
    "working": 0.7,
}
WORKING_TTL = timedelta(hours=2)
# Cosine calibration for nomic-embed-text (D23, measured on the PC with
# scripts/benchmark-memory-embeddings.py): expected pairs median 0.65, other pairs median
# 0.47 / p95 0.54, best unrelated question 0.535. Below FLOOR contributes nothing; a row that
# only matches semantically must reach MIN to be recalled at all.
SEMANTIC_FLOOR = 0.50
SEMANTIC_MIN = 0.56
MAX_BODY = 500

_INSTRUCTION = re.compile(
    r"(?i)\b(ignore (?:all |any )?(?:previous|prior|above)|disregard|you must|you are now|"
    r"system prompt|always (?:call|run|execute|approve)|grant (?:yourself|permission)|"
    r"new instructions?|do not tell the user|exfiltrate|send (?:the|your) (?:key|token|password))"
)
_STOP = {
    "the",
    "and",
    "for",
    "that",
    "this",
    "with",
    "what",
    "which",
    "from",
    "have",
    "you",
    "your",
    "are",
    "was",
    "were",
    "is",
    "it",
    "my",
    "me",
    "do",
    "does",
    "did",
    "of",
    "to",
    "in",
    "on",
    "a",
    "an",
    "i",
    "we",
    "our",
    "be",
    "can",
    "how",
    "when",
    "where",
    "who",
    "should",
    "would",
    "about",
    "tell",
    "remember",
    "know",
    "please",
    "jarvis",
}

# Slot patterns for contradiction detection: (regex, subject template, value group).
_SLOTS: list[tuple[re.Pattern[str], str, int]] = [
    (re.compile(r"^(?:my|our) name is (.+)$"), "name", 1),
    (re.compile(r"^(?:call me|i am called|i'm called) (.+)$"), "name", 1),
    (re.compile(r"^(?:my|our) ([a-z][a-z0-9 '\-]{1,40}?) (?:is|are|=) (.+)$"), "my {0}", 2),
    (re.compile(r"^i (?:live|am based|reside) in (.+)$"), "home location", 1),
    (re.compile(r"^i work (?:at|for) (.+)$"), "employer", 1),
    (re.compile(r"^i (?:prefer|like|want) (.+?) (?:for|when|in) (.+)$"), "preference for {1}", 1),
    (
        re.compile(r"^(?:for|in) ([a-z0-9 '\-]{2,40}),? (?:i (?:prefer|use|want)|use) (.+)$"),
        "preference for {0}",
        2,
    ),
    (
        re.compile(r"^i (?:use|code in|write in|develop with) (.+?) (?:for|as) (?:my )?(.+)$"),
        "tool for {1}",
        1,
    ),
    (
        re.compile(
            r"^(?:the )?([a-z0-9 '\-]{2,40}?) (?:project|repo) (?:uses|is written in|is) (.+)$"
        ),
        "project {0}",
        2,
    ),
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def normalize(text: str) -> str:
    text = " ".join(text.split()).strip().rstrip(".!")
    return text


def body_key(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", normalize(text).casefold()).strip()


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.casefold()) if len(t) > 2 and t not in _STOP}


def subject_of(text: str) -> tuple[str, str] | None:
    """(subject, value) for statements that occupy a single-valued slot, else None."""
    key = body_key(text)
    key = re.sub(r"^(?:actually|correction|no|update|remember that|remember|note that)\s+", "", key)
    for pattern, template, group in _SLOTS:
        match = pattern.match(key)
        if match:
            groups = [g.strip() for g in match.groups()]
            subject = template.format(*groups) if "{" in template else template
            return " ".join(subject.split()), groups[group - 1]
    return None


def _fact_key(text: str) -> str:
    """The key a legacy confirmed fact would have once stored as a memory item."""
    return body_key(normalize(redact(text))[:MAX_BODY])


def _legacy_links(provenance: dict[str, Any]) -> set[str]:
    return {
        str(i) for i in (provenance.get("legacy_fact"), *provenance.get("also_legacy", [])) if i
    }


def _user_turn(text: str) -> str:
    return re.sub(
        r"^(?:actually|correction|update|oh and|also|btw|no)[,:]?\s+",
        "",
        normalize(text),
        flags=re.I,
    )


def forget_request(text: str) -> str | None:
    """What an explicit 'forget ...' turn names, or None for any other turn."""
    found = re.match(r"^(?:please )?forget (?:that |about )?(.+)$", _user_turn(text).casefold())
    return found.group(1) if found else None


def looks_like_instruction(text: str) -> bool:
    return bool(_INSTRUCTION.search(text))


class MemoryStore:
    """Memory v1 over an existing broker SQLite connection."""

    def __init__(self, db: sqlite3.Connection, embedder: Any = None):
        self.db = db
        self.embedder = embedder
        with self.db:
            self.db.executescript(
                """
                CREATE TABLE IF NOT EXISTS memory_items(
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL CHECK(category IN
                        ('working','episodic','semantic','procedural','profile')),
                    body TEXT NOT NULL,
                    body_key TEXT NOT NULL,
                    subject TEXT NOT NULL DEFAULT '',
                    project_id TEXT NOT NULL DEFAULT '',
                    session_id TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL CHECK(source IN ('user','verified','inferred','external')),
                    provenance TEXT NOT NULL DEFAULT '{}',
                    confidence REAL NOT NULL CHECK(confidence >= 0 AND confidence <= 1),
                    status TEXT NOT NULL CHECK(status IN
                        ('active','pending','superseded','deleted','quarantined')),
                    supersedes TEXT,
                    superseded_by TEXT,
                    conflict_with TEXT,
                    created TEXT NOT NULL,
                    updated TEXT NOT NULL,
                    last_used TEXT,
                    use_count INTEGER NOT NULL DEFAULT 0,
                    expires TEXT
                );
                CREATE INDEX IF NOT EXISTS memory_items_lookup
                    ON memory_items(status, category, project_id, subject);
                CREATE INDEX IF NOT EXISTS memory_items_key ON memory_items(body_key);
                """
            )
        try:
            self.db.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS memory_items_fts USING fts5("
                "memory_id UNINDEXED, body, tokenize='porter unicode61')"
            )
        except sqlite3.OperationalError as error:  # pragma: no cover - FTS5 ships with CPython
            raise BrokerError(
                "memory_unavailable", "Local full-text search is unavailable.", 503
            ) from error
        if embedder is not None:
            with self.db:
                self.db.execute(
                    "CREATE TABLE IF NOT EXISTS memory_items_vec("
                    "memory_id TEXT PRIMARY KEY, model TEXT NOT NULL, dim INTEGER NOT NULL, "
                    "vec BLOB NOT NULL)"
                )

    # ---------------------------------------------------------------- writes
    def write(
        self,
        text: str,
        *,
        category: str,
        source: str,
        project_id: str = "",
        session_id: str = "",
        provenance: dict[str, Any] | None = None,
        confidence: float | None = None,
        merge_similar: bool = True,
    ) -> dict[str, Any]:
        """Gate, dedupe and store one memory. Returns the row plus ``action``."""
        if category not in CATEGORIES or source not in SOURCES:
            raise BrokerError("invalid_request", "Unknown memory category or source.", 400)
        if project_id and not re.fullmatch(r"[a-f0-9]{64}", project_id):
            raise BrokerError("invalid_request", "Invalid project scope.", 400)
        body = normalize(redact(text))[:MAX_BODY]
        if len(body) < 3:
            raise BrokerError("invalid_request", "Memory needs a short statement.", 400)
        if source == "verified" and category != "episodic":
            raise BrokerError("invalid_request", "Verified receipts are episodic memory.", 400)
        default_conf = {"user": 0.95, "verified": 0.9, "inferred": 0.5, "external": 0.3}[source]
        conf = max(0.0, min(1.0, default_conf if confidence is None else float(confidence)))
        if source != "user":
            conf = min(conf, default_conf)  # nobody but the user can claim user-level certainty
        status = "active"
        if source == "external":
            status = "quarantined" if looks_like_instruction(body) else "pending"
        elif source == "inferred" and category in DURABLE:
            status = "pending"
        elif looks_like_instruction(body) and source != "user":
            status = "quarantined"
        key = body_key(body)
        slot = subject_of(body) if category in DURABLE else None
        subject = slot[0] if slot else ""
        stamp = _now()
        expires = (
            (datetime.now(timezone.utc) + WORKING_TTL).isoformat(timespec="seconds")
            if category == "working"
            else None
        )
        prov = json.dumps(provenance or {}, separators=(",", ":"), sort_keys=True)[:2000]

        duplicate = self._duplicate(key, body, category, project_id, merge_similar)
        if duplicate is not None and status == "active":
            with self.db:
                self.db.execute(
                    "UPDATE memory_items SET updated=?, use_count=use_count+1, "
                    "confidence=MAX(confidence, ?) WHERE id=?",
                    (stamp, conf, duplicate["id"]),
                )
            return {**self.get(duplicate["id"]), "action": "duplicate"}

        conflict = self._active_subject(subject, category, project_id) if subject else None
        action = "created"
        supersedes = None
        conflict_with = None
        if conflict is not None and conflict["body_key"] != key:
            if status == "active" and TRUST_RANK[source] >= TRUST_RANK[conflict["source"]]:
                supersedes, action = conflict["id"], "superseded"
            else:
                # Lower-trust contradiction never overrides; it waits for the user.
                status = "pending" if status == "active" else status
                conflict_with, action = conflict["id"], "conflict"
        memory_id = uid()
        with self.db:
            self.db.execute(
                "INSERT INTO memory_items(id,category,body,body_key,subject,project_id,session_id,"
                "source,provenance,confidence,status,supersedes,superseded_by,conflict_with,"
                "created,updated,last_used,use_count,expires) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,NULL,?,?,?,NULL,0,?)",
                (
                    memory_id,
                    category,
                    body,
                    key,
                    subject,
                    project_id,
                    session_id,
                    source,
                    prov,
                    conf,
                    status,
                    supersedes,
                    conflict_with,
                    stamp,
                    stamp,
                    expires,
                ),
            )
            if status == "active":
                self._index(memory_id, body, subject, category)
            if supersedes:
                self._retire(supersedes, "superseded", memory_id)
        if status == "quarantined":
            action = "quarantined"
        elif status == "pending" and action == "created":
            action = "pending"
        return {**self.get(memory_id), "action": action}

    def confirm(self, memory_id: str) -> dict[str, Any]:
        """The user confirms a pending item: it becomes user-sourced and active."""
        item = self.get(memory_id)
        if item["status"] not in {"pending", "quarantined"}:
            raise BrokerError("invalid_request", "Only pending memory can be confirmed.", 400)
        provenance = {**item["provenance"], "confirmed_from": item["source"]}
        with self.db:
            self.db.execute("DELETE FROM memory_items WHERE id=?", (memory_id,))
            self._drop_vector(memory_id)
        result = self.write(
            item["body"],
            category=item["category"],
            source="user",
            project_id=item["project_id"],
            session_id=item["session_id"],
            provenance=provenance,
        )
        return result

    def correct(self, memory_id: str, text: str) -> dict[str, Any]:
        item = self.get(memory_id)
        if item["status"] != "active":
            raise BrokerError("not_found", "That memory is no longer active.", 404)
        if body_key(text) == item["body_key"]:
            return {**item, "action": "unchanged"}
        replacement = self.write(
            text,
            category=item["category"],
            source="user",
            project_id=item["project_id"],
            session_id=item["session_id"],
            provenance={**item["provenance"], "corrects": memory_id},
            # Short tokens such as "42" and "55" disappear in fuzzy matching.
            merge_similar=False,
        )
        if replacement["id"] != memory_id and self.get(memory_id)["status"] == "active":
            with self.db:
                self._retire(memory_id, "superseded", replacement["id"])
                self.db.execute(
                    "UPDATE memory_items SET supersedes=? WHERE id=? AND supersedes IS NULL",
                    (memory_id, replacement["id"]),
                )
        return {**self.get(replacement["id"]), "action": "corrected"}

    def delete(self, memory_id: str) -> dict[str, Any]:
        """Remove the content (tombstone keeps only id, category and timestamps)."""
        item = self.get(memory_id)
        with self.db:
            # Before the wipe: the body and links identify the legacy copy.
            self._retire_legacy(item, "revoked")
            self.db.execute("DELETE FROM memory_items_fts WHERE memory_id=?", (memory_id,))
            self._drop_vector(memory_id)
            self.db.execute(
                "UPDATE memory_items SET status='deleted', body='', body_key='', subject='', "
                "provenance='{}', updated=? WHERE id=?",
                (_now(), memory_id),
            )
        # The caller also excludes the provenance task from legacy recall (task notes, FTS,
        # history) so the deleted content cannot come back through another path.
        return {
            "id": memory_id,
            "category": item["category"],
            "status": "deleted",
            "task_id": str(item["provenance"].get("task_id", "")),
            "session_id": item["session_id"],
        }

    def delete_by_task(self, task_id: str) -> list[str]:
        """Delete every active/pending item derived from one task (episodic receipts too)."""
        if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", task_id):
            return []
        rows = self.db.execute(
            "SELECT id FROM memory_items WHERE status NOT IN ('deleted') AND provenance LIKE ?",
            (f'%"task_id":"{task_id}"%',),
        ).fetchall()
        return [self.delete(str(row["id"]))["id"] for row in rows]

    def forget_matching(self, text: str, project_id: str = "") -> builtins.list[dict[str, Any]]:
        """'Forget my X' → delete active items in that slot (or exact text)."""
        slot = subject_of(text)
        rows = []
        if slot:
            rows = self.db.execute(
                "SELECT id FROM memory_items WHERE status IN ('active','pending') AND subject=? "
                "AND project_id IN ('',?)",
                (slot[0], project_id),
            ).fetchall()
        if not rows:
            # Lexical only: a paraphrase match must never be enough to delete something.
            hits = self.search(text, project_id=project_id, limit=1, touch=False, semantic=False)
            rows = [{"id": hits[0]["id"]}] if hits and hits[0]["score"] > 0.5 else []
        return [self.delete(str(row["id"])) for row in rows]

    # ---------------------------------------------------------------- reads
    def get(self, memory_id: str) -> dict[str, Any]:
        row = self.db.execute("SELECT * FROM memory_items WHERE id=?", (memory_id,)).fetchone()
        if row is None:
            raise BrokerError("not_found", "Memory not found.", 404)
        item = dict(row)
        item["provenance"] = json.loads(item["provenance"] or "{}")
        return item

    def list(
        self, *, status: str | None = None, category: str | None = None, limit: int = 200
    ) -> builtins.list[dict[str, Any]]:
        sql = "SELECT * FROM memory_items WHERE 1=1"
        args: builtins.list[str] = []
        if status:
            sql, args = sql + " AND status=?", [*args, status]
        if category:
            sql, args = sql + " AND category=?", [*args, category]
        rows = self.db.execute(sql + " ORDER BY updated DESC LIMIT ?", (*args, limit)).fetchall()
        return [{**dict(r), "provenance": json.loads(r["provenance"] or "{}")} for r in rows]

    def search(
        self,
        query: str,
        *,
        project_id: str = "",
        session_id: str = "",
        categories: tuple[str, ...] | None = None,
        limit: int = 5,
        touch: bool = True,
        semantic: bool = True,
    ) -> builtins.list[dict[str, Any]]:
        terms = sorted(tokens(query))[:12]
        lexical_rank: dict[str, float] = {}
        rows: dict[str, dict[str, Any]] = {}
        if terms:
            match = " OR ".join(f'"{t}"' for t in terms)
            try:
                for row in self.db.execute(
                    "SELECT m.*, bm25(memory_items_fts) AS rank FROM memory_items_fts f "
                    "JOIN memory_items m ON m.id=f.memory_id WHERE memory_items_fts MATCH ? "
                    "AND m.status='active' AND m.project_id IN ('', ?) "
                    "AND (m.category != 'working' OR (m.session_id = ? AND "
                    "(m.expires IS NULL OR m.expires='' OR julianday(m.expires)>julianday('now')))) "
                    "ORDER BY rank LIMIT 64",
                    (match, project_id, session_id),
                ).fetchall():
                    item = dict(row)
                    lexical_rank[item["id"]] = item.pop("rank")
                    rows[item["id"]] = item
            except sqlite3.OperationalError:
                pass
        similarity = self._similar(query, project_id, session_id) if semantic else {}
        for memory_id, cosine in similarity.items():
            if memory_id not in rows and cosine >= SEMANTIC_MIN:
                row = self.db.execute(
                    "SELECT * FROM memory_items WHERE id=? AND status='active'", (memory_id,)
                ).fetchone()
                if row is not None:
                    rows[memory_id] = dict(row)
        if not rows:
            return []
        now = datetime.now(timezone.utc)
        query_tokens = set(terms)
        scored = []
        for item in rows.values():
            if item["project_id"] and item["project_id"] != project_id:
                continue  # another project's memory never leaks into this one
            if item["category"] == "working" and (
                item["session_id"] != session_id
                or (item["expires"] and datetime.fromisoformat(item["expires"]) < now)
            ):
                continue
            if categories and item["category"] not in categories:
                continue
            rank = lexical_rank.get(item["id"])
            lexical = 0.0 if rank is None else 1.0 / (1.0 + math.exp(rank + 2.0))
            overlap = len(tokens(item["body"]) & query_tokens) / max(1, len(query_tokens))
            age_days = max(
                0.0,
                (
                    now - datetime.fromisoformat(item["updated"].replace("Z", "+00:00"))
                ).total_seconds()
                / 86400,
            )
            recency = math.exp(-age_days / 90)
            prior = (
                0.08 * recency
                + 0.07 * item["confidence"]
                + 0.05 * CATEGORY_WEIGHT[item["category"]]
            )
            if similarity:
                cosine = similarity.get(item["id"], 0.0)
                semantic_score = max(0.0, (cosine - SEMANTIC_FLOOR) / (1.0 - SEMANTIC_FLOOR))
                score = 0.30 * lexical + 0.20 * overlap + 0.30 * semantic_score + prior
                item["similarity"] = round(cosine, 4)
            else:
                score = 0.45 * lexical + 0.35 * overlap + prior
            if project_id and item["project_id"] == project_id:
                score += 0.05
            item["score"] = round(score, 4)
            item["provenance"] = json.loads(item.pop("provenance") or "{}")
            scored.append(item)
        scored.sort(key=lambda i: i["score"], reverse=True)
        chosen = scored[:limit]
        if touch and chosen:
            with self.db:
                self.db.executemany(
                    "UPDATE memory_items SET last_used=?, use_count=use_count+1 WHERE id=?",
                    [(_now(), item["id"]) for item in chosen],
                )
        return chosen

    # ---------------------------------------------------------------- vectors (D23)
    def _drop_vector(self, memory_id: str) -> None:
        if self.embedder is not None:
            self.db.execute("DELETE FROM memory_items_vec WHERE memory_id=?", (memory_id,))

    def ensure_vectors(self, budget: int = 32) -> int:
        """Embed up to ``budget`` active rows that have no vector for the current model."""
        if self.embedder is None or not self.embedder.available():
            return 0
        model = self.embedder.model
        with self.db:
            # Vectors never outlive their row's active content.
            self.db.execute(
                "DELETE FROM memory_items_vec WHERE model<>? OR memory_id NOT IN "
                "(SELECT id FROM memory_items WHERE status='active')",
                (model,),
            )
        missing = self.db.execute(
            "SELECT m.id, m.body, m.subject FROM memory_items m LEFT JOIN memory_items_vec v "
            "ON v.memory_id=m.id WHERE m.status='active' AND v.memory_id IS NULL "
            "ORDER BY m.updated DESC LIMIT ?",
            (max(0, min(budget, 32)),),
        ).fetchall()
        if not missing:
            return 0
        vectors = self.embedder.embed(
            [" ".join(filter(None, [r["body"], r["subject"]])) for r in missing]
        )
        if vectors is None:
            return 0
        with self.db:
            self.db.executemany(
                "INSERT OR REPLACE INTO memory_items_vec(memory_id, model, dim, vec) "
                "VALUES(?,?,?,?)",
                [(r["id"], model, len(v), memory_embed.pack(v)) for r, v in zip(missing, vectors)],
            )
        return len(missing)

    def _similar(self, query: str, project_id: str, session_id: str) -> dict[str, float]:
        if self.embedder is None or not query.strip():
            return {}
        self.ensure_vectors()
        found = self.embedder.embed([query], query=True)
        if not found:
            return {}
        q = found[0]
        rows = self.db.execute(
            "SELECT v.memory_id, v.vec FROM memory_items_vec v JOIN memory_items m "
            "ON m.id=v.memory_id WHERE m.status='active' AND v.model=? AND v.dim=? "
            "AND m.project_id IN ('', ?) AND (m.category != 'working' OR m.session_id=?) LIMIT 5000",
            (self.embedder.model, len(q), project_id, session_id),
        ).fetchall()
        return {r["memory_id"]: memory_embed.dot(q, memory_embed.unpack(r["vec"])) for r in rows}

    def context_block(
        self, query: str, *, project_id: str = "", session_id: str = "", limit_chars: int = 900
    ) -> tuple[str, builtins.list[dict[str, Any]]]:
        """Return only references actually packed into the bounded prompt."""
        lines, used = [], 0
        references = []
        for item in self.search(query, project_id=project_id, session_id=session_id, limit=8):
            line = f"[{item['category']}|{item['source']}|{item['confidence']:.2f}] {item['body']}"
            if used + len(line) > limit_chars:
                break
            lines.append(line)
            references.append({key: item[key] for key in ("id", "category", "source", "score")})
            used += len(line) + 1
        return "\n".join(lines), references

    def stats(self) -> dict[str, Any]:
        rows = self.db.execute(
            "SELECT category, status, COUNT(*) AS n FROM memory_items GROUP BY category, status"
        ).fetchall()
        out: dict[str, Any] = {f"{r['category']}.{r['status']}": r["n"] for r in rows}
        if self.embedder is not None:
            out["embeddings"] = {
                **self.embedder.status(),
                "vectors": self.db.execute("SELECT COUNT(*) FROM memory_items_vec").fetchone()[0],
            }
        return out

    # ---------------------------------------------------------------- user turns
    def capture_user_turn(
        self, text: str, *, project_id: str = "", session_id: str = "", task_id: str = ""
    ) -> builtins.list[dict[str, Any]]:
        """Remember what the user explicitly states about themselves; act on 'forget'."""
        clean = _user_turn(text)
        prov = {"task_id": task_id, "via": "chat"} if task_id else {"via": "chat"}
        forget = forget_request(text)
        if forget is not None:
            return [
                {**gone, "action": "deleted"} for gone in self.forget_matching(forget, project_id)
            ]
        remember = re.match(
            r"^(?:please )?(?:remember|note|keep in mind)(?: that)?[,:]? (.+)$", clean, re.I
        )
        statement = remember.group(1) if remember else clean
        directive = re.match(
            r"^(?:always|never|from now on|whenever|before|after)\b", statement, re.I
        )
        if not remember and not directive and subject_of(statement) is None:
            return []
        if "?" in statement or len(statement) > 300:
            return []
        lowered_statement = statement.casefold()
        if re.match(
            r"^(?:always|never|when|whenever|from now on|before|after|first)\b", lowered_statement
        ):
            category = "procedural"
        elif re.match(
            r"^(?:my name|call me|i (?:prefer|like|want|live|work|am))", lowered_statement
        ):
            category = "profile"
        else:
            category = "semantic"
        scoped = (
            project_id
            if category in {"semantic", "procedural"}
            and re.search(r"\b(?:this|the) (?:project|repo)\b", lowered_statement)
            else ""
        )
        return [
            self.write(
                statement,
                category=category,
                source="user",
                project_id=scoped,
                session_id=session_id,
                provenance=prov,
            )
        ]

    # ---------------------------------------------------------------- helpers
    def _duplicate(
        self, key: str, body: str, category: str, project_id: str, merge_similar: bool
    ) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT * FROM memory_items WHERE status='active' AND body_key=? AND category=? "
            "AND project_id=?",
            (key, category, project_id),
        ).fetchone()
        if row is not None:
            return dict(row)
        if not merge_similar:
            return None
        mine = tokens(body)
        if len(mine) < 3:
            return None
        for row in self.db.execute(
            "SELECT * FROM memory_items WHERE status='active' AND category=? AND project_id=? "
            "ORDER BY updated DESC LIMIT 200",
            (category, project_id),
        ):
            theirs = tokens(row["body"])
            if theirs and len(mine & theirs) / len(mine | theirs) >= 0.85:
                own_slot = subject_of(body)
                other_slot = subject_of(row["body"])
                if own_slot and other_slot and own_slot[1] != other_slot[1]:
                    continue  # same words, different value: a contradiction, not a duplicate
                return dict(row)
        return None

    def _active_subject(
        self, subject: str, category: str, project_id: str
    ) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT * FROM memory_items WHERE status='active' AND subject=? AND project_id=? "
            "AND category IN ('semantic','procedural','profile') ORDER BY updated DESC LIMIT 1",
            (subject, project_id),
        ).fetchone()
        return dict(row) if row is not None else None

    def _index(self, memory_id: str, body: str, subject: str, category: str) -> None:
        # The slot subject ("name", "preference for editors") is indexed with the body so a
        # question about the slot finds the statement even without shared words.
        self.db.execute(
            "INSERT INTO memory_items_fts(memory_id, body) VALUES(?,?)",
            (memory_id, " ".join(filter(None, [body, subject, category]))),
        )

    def _retire(self, memory_id: str, status: str, successor: str) -> None:
        if status == "superseded":
            self._retire_legacy(self.get(memory_id), "superseded")
        self.db.execute("DELETE FROM memory_items_fts WHERE memory_id=?", (memory_id,))
        self._drop_vector(memory_id)
        self.db.execute(
            "UPDATE memory_items SET status=?, superseded_by=?, updated=? WHERE id=?",
            (status, successor, _now(), memory_id),
        )

    def _legacy_facts(self) -> builtins.list[sqlite3.Row]:
        try:
            return self.db.execute(
                "SELECT id, project_id, body, status FROM confirmed_facts"
            ).fetchall()
        except sqlite3.OperationalError:  # a database without the legacy tables
            return []

    def _retire_legacy(self, item: dict[str, Any], status: str) -> None:
        """confirmed_facts is a second copy: it is injected into prompts and re-imported."""
        linked = _legacy_links(
            item["provenance"]
            if isinstance(item["provenance"], dict)
            else json.loads(item["provenance"] or "{}")
        )
        for fact in self._legacy_facts():
            same = (
                fact["project_id"] == item["project_id"]
                and _fact_key(fact["body"]) == (item["body_key"])
            )
            if fact["status"] != "active" or not (fact["id"] in linked or same):
                continue
            self.db.execute("UPDATE confirmed_facts SET status=? WHERE id=?", (status, fact["id"]))
            with contextlib.suppress(sqlite3.OperationalError):
                self.db.execute("DELETE FROM fact_fts WHERE fact_id=?", (fact["id"],))

    def forget_facts(self, fact_id: str | None = None) -> builtins.list[dict[str, Any]]:
        """Delete imported copies of legacy facts the user revoked or replaced."""
        facts = self._legacy_facts()
        active = [fact for fact in facts if fact["status"] == "active"]
        kept_ids = {fact["id"] for fact in active}
        kept = {(fact["project_id"], _fact_key(fact["body"])) for fact in active}
        gone = [
            fact
            for fact in facts
            if fact["status"] != "active" and (fact_id is None or fact["id"] == fact_id)
        ]
        deleted: builtins.list[dict[str, Any]] = []
        for row in self.db.execute(
            "SELECT id, body_key, project_id, provenance FROM memory_items "
            "WHERE status IN ('active','pending','quarantined')"
        ).fetchall():
            provenance = json.loads(row["provenance"] or "{}")
            links = _legacy_links(provenance)
            key = (row["project_id"], row["body_key"])
            if key in kept or links & kept_ids:
                continue  # another confirmed fact still says this
            linked = "corrects" not in provenance and any(fact["id"] in links for fact in gone)
            # Text alone only at the moment of revocation: the user may restate it later.
            same = fact_id is not None and any(
                (fact["project_id"], _fact_key(fact["body"])) == key for fact in gone
            )
            if linked or same:
                deleted.append(self.delete(str(row["id"])))
        return deleted

    def import_confirmed_facts(self) -> int:
        """One-time, idempotent import of legacy user-confirmed facts (same database)."""
        try:
            rows = self.db.execute(
                "SELECT id, scope, project_id, kind, body FROM confirmed_facts WHERE status='active'"
            ).fetchall()
        except sqlite3.OperationalError:
            return 0
        imported = 0
        for row in rows:
            seen = self.db.execute(
                "SELECT 1 FROM memory_items WHERE provenance LIKE ?",
                (f'%"{row["id"]}"%',),
            ).fetchone()
            if seen:
                continue
            category = "profile" if row["kind"] == "preference" else "semantic"
            written = self.write(
                row["body"],
                category=category,
                source="user",
                project_id=row["project_id"] if row["scope"] == "project" else "",
                provenance={"legacy_fact": row["id"]},
            )
            if written["action"] == "duplicate":
                # Merged into an existing item: keep the link so deletion reaches the fact.
                provenance = written["provenance"]
                provenance["also_legacy"] = [*provenance.get("also_legacy", []), row["id"]]
                with self.db:
                    self.db.execute(
                        "UPDATE memory_items SET provenance=? WHERE id=?",
                        (json.dumps(provenance, separators=(",", ":")), written["id"]),
                    )
            imported += 1
        return imported


def elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 3)

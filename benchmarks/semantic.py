"""Semantic goal compiler (Phase 4B): goal text -> typed IR -> checked plan -> contract admission.

Layers, each able to refuse:
  parse         generic English operation lexicon (verbs x slots) -> typed IR. Unparsed residue, negation,
                conditionals other than the one supported fallback form, and unresolved references are refused.
  compile_goal  binds the IR to the real set of present files and checks every precondition with the same
                `apply_op` the skill binder uses. Misleading goals fail on desired state, not on wording.
  contract_of   typed, versioned, evidence-carrying contract derived from a *promoted* skill.
  admit         a compiled plan may run unattended only if approved contracts cover it exactly, and the
                composition is effect-compatible. Anything else is refused and the caller falls back.
  retrieve      lexical similarity ranks candidates only. It returns no authority and nothing consumes it
                as a gate: `admit` never looks at a similarity score.

The authorization kernel (`exec_engine.validate` + `Engine`) stays authoritative for every executed step; the
compiler never sees the grant, so it cannot widen it. No family-specific sentence patterns live here.
"""

import json
import math
import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any, NamedTuple

from .exec_engine import Step
from .exp_learning import run_steps
from .experience import (
    MAX_GOAL,
    MIN_VALIDATION,
    Episode,
    Evidence,
    PromotionError,
    Skill,
    apply_op,
    goal_sha,
    is_promoted,
    skill_sha,
)
from .sandbox_tasks import Task


class Refusal(NamedTuple):
    reason: str
    detail: str = ""


class Clause(NamedTuple):
    intent: str  # copy | move | write | delete | keep
    args: tuple[str, ...]
    deferred: bool = False


class Fallback(NamedTuple):
    target: str
    alt: str


class GoalIR(NamedTuple):
    clauses: tuple[Clause, ...]
    fallbacks: tuple[Fallback, ...]
    refusal: Refusal | None = None


class Compiled(NamedTuple):
    ir: GoalIR
    steps: tuple[Step, ...] | None
    refusal: Refusal | None
    deferred: tuple[Clause, ...]


# --- generic operation lexicon: verbs and slot shapes, no task-family sentences -----------------------------

_W = r"[\w.-]+"
_A, _B, _V = f"(?P<a>{_W})", f"(?P<b>{_W})", f"(?P<v>{_W})"
_DET = r"(?:the |a |an )?"
_PREP = r"(?:to|into|as|in|at|under(?: the name)?)"
_COPY_V = (
    r"(?:back(?:s|ed|ing)? up|copy|copies|copied|copying|duplicat(?:e|es|ed|ing)|archiv(?:e|es|ed|ing)"
    r"|snapshot(?:s|ted|ting)?|clon(?:e|es|ed|ing)|mirror(?:s|ed|ing)?|stash(?:es|ed|ing)?"
    r"|publish(?:es|ed|ing)?)"
)
_DEL_V = (
    r"(?:remov(?:e|es|ed|ing)|delet(?:e|es|ed|ing)|eras(?:e|es|ed|ing)|discard(?:s|ed|ing)?"
    r"|trash(?:es|ed|ing)?)"
)
_MOVE_V = r"(?:mov(?:e|es|ed|ing)|renam(?:e|es|ed|ing)|rotat(?:e|es|ed|ing))"
_PUT_V = r"(?:writ(?:e|es|ing)|record(?:s|ed|ing)?|put(?:s|ting)?)"
_FLAGS = re.IGNORECASE
_PATTERNS: tuple[tuple[str, re.Pattern[str], tuple[str, ...]], ...] = tuple(
    (intent, re.compile(rx, _FLAGS), groups)
    for intent, rx, groups in (
        ("copy", rf"^{_COPY_V} {_DET}(?:file )?{_A} {_PREP} {_B}$", ("a", "b")),
        (
            "copy",
            rf"^(?:keep|make|save|store|put|place|leave) {_DET}(?:copy|duplicate|backup) of {_A} {_PREP} {_B}$",
            ("a", "b"),
        ),
        ("copy", rf"^(?:store|save|file) {_A} (?:as|under(?: the name)?) {_B}$", ("a", "b")),
        ("move", rf"^{_MOVE_V} {_A} {_PREP} {_B}$", ("a", "b")),
        ("write", rf"^{_PUT_V} {_V} (?:to|into|in) {_A}$", ("a", "v")),
        (
            "create",
            rf"^creat(?:e|es|ed|ing) {_A} (?:holding|containing|with|having) {_V}$",
            ("a", "v"),
        ),
        (
            "write",
            rf"^(?:sets?|setting|chang(?:e|es|ed|ing)|updat(?:e|es|ed|ing)) {_A} to {_V}$",
            ("a", "v"),
        ),
        (
            "write",
            rf"^(?:replac(?:e|es|ed|ing)|overwrit(?:e|es|ing)) {_A} with {_V}$",
            ("a", "v"),
        ),
        ("delete", rf"^{_DEL_V} {_DET}(?:original |old )?(?:file )?{_A}$", ("a",)),
        (
            "keep",
            rf"^(?:keep|retain|preserve|leave) {_DET}(?:original )?{_A}(?: (?:in place|alone|untouched|as is))?$",
            ("a",),
        ),
    )
)
_FALLBACK = re.compile(
    rf"^if {_A} (?:already )?(?:exists?|is (?:present|taken|there))(?:,)? (?:use|choose|pick) {_B} instead$",
    _FLAGS,
)
_NEG = re.compile(
    r"\b(?:not|never|don't|dont|doesn't|without|unless|except|avoid|rather than|no longer|nothing)\b|instead of",
    _FLAGS,
)
_CONN = re.compile(r"[,;]?\s*\b(and only then|and then|then|before|after)\b,?\s*|;\s*", _FLAGS)
_LEAD = re.compile(r"^(?:(?:then|and|also|next|please),?\s+)+", _FLAGS)
_LATER = re.compile(r"\s+(?:later|afterwards|eventually|tomorrow|at some point|someday)$", _FLAGS)
_NAME_SLOTS = {
    "copy": (0, 1),
    "move": (0, 1),
    "write": (0,),
    "create": (0,),
    "delete": (0,),
    "keep": (0,),
}


def _refuse(reason: str, detail: str = "") -> GoalIR:
    return GoalIR((), (), Refusal(reason, detail[:80]))


def _clause(text: str) -> Clause | None:
    deferred = bool(_LATER.search(text))
    text = _LATER.sub("", text).strip()
    for intent, rx, groups in _PATTERNS:
        m = rx.match(text)
        if m:
            return Clause(intent, tuple(m.group(g) for g in groups), deferred)
    return None


def _ordered_parts(body: str) -> list[str] | None:
    pieces = _CONN.split(body)
    texts, conns = pieces[0::2], [c for c in pieces[1::2]]
    # re.split returns None for the ';' alternative's missing group
    conns = [(c or "then").lower() for c in conns]
    if len(texts) == 1:
        return texts
    if "after" in conns and len(texts) > 2:
        return None
    out = [texts[0]]
    for conn, nxt in zip(conns, texts[1:], strict=False):
        if conn == "after":
            out.insert(len(out) - 1, nxt)
        else:
            out.append(nxt)
    return out


def parse(goal: str) -> GoalIR:
    if len(goal) > MAX_GOAL:
        return _refuse("goal-too-long")
    text = goal.strip()
    if not text or "\x00" in text or not text.isascii():
        return _refuse("unsupported-intent", "empty or non-ascii goal")
    clauses: list[Clause] = []
    fallbacks: list[Fallback] = []
    for sentence in (s.strip() for s in re.split(r"(?<=\.)\s+", text)):
        body = sentence.rstrip(".").strip()
        if not body:
            continue
        fb = _FALLBACK.match(body)
        if fb:
            fallbacks.append(Fallback(fb.group("a"), fb.group("b")))
            continue
        if _NEG.search(body):
            return _refuse("negation", body)
        parts = _ordered_parts(body)
        if parts is None:
            return _refuse("unsupported-intent", "unsupported clause ordering")
        for part in parts:
            c = _clause(_LEAD.sub("", part.strip()))
            if c is None:
                return _refuse("unsupported-intent", part)
            clauses.append(c)
    if not clauses:
        return _refuse("unsupported-intent", "no operations")
    return GoalIR(tuple(clauses), tuple(fallbacks))


def _is_it(name: str) -> bool:
    return name.lower() == "it"


def compile_goal(goal: str, files: Iterable[str]) -> Compiled:
    return plan_ir(parse(goal), files)


def plan_ir(ir: GoalIR, files: Iterable[str]) -> Compiled:
    """Bind a typed IR (from any parser) to the real file state; every precondition is checked here."""
    if ir.refusal:
        return Compiled(ir, None, ir.refusal, ())
    initial = set(files)
    present = set(initial)
    steps: list[Step] = []
    deferred: list[Clause] = []
    keeps: list[str] = []
    redirected: dict[str, str] = {}
    prev: Clause | None = None

    def fail(reason: str, detail: str = "") -> Compiled:
        return Compiled(ir, None, Refusal(reason, detail[:80]), tuple(deferred))

    for cl in ir.clauses:
        if cl.deferred:
            deferred.append(cl)
            continue
        args = list(cl.args)
        op = "write" if cl.intent == "create" else cl.intent
        for idx in _NAME_SLOTS[cl.intent]:
            if not _is_it(args[idx]):
                continue
            if any(f.lower() == "it" for f in initial | present):
                return fail("ambiguous-reference", "'it' is also a file name")
            if prev is None or prev.intent not in ("write", "keep"):
                return fail(
                    "ambiguous-reference", f"'it' after {prev.intent if prev else 'nothing'}"
                )
            args[idx] = prev.args[0]
        if any(args[i] in redirected for i in _NAME_SLOTS[cl.intent]):
            return fail("fallback-conflict", "a later clause names a redirected resource")
        target = {"copy": 1, "move": 1, "write": 0, "create": 0}.get(cl.intent)
        if target is not None:  # a conditional fallback redirects whatever this clause would create
            for fb in ir.fallbacks:
                if args[target] == fb.target and args[target] in present:
                    redirected[fb.target] = fb.alt
                    args[target] = fb.alt
                    break
        if cl.intent == "create" and args[0] in present:
            return fail("precondition-violated", f"create {args[0]}: already exists")
        if op == "write":
            if _is_it(args[1]):
                return fail("ambiguous-reference", "'it' as written content")
            if args[1] in present:
                return fail("precondition-violated", f"write {args[1]}: value names a file")
        if cl.intent == "keep":
            if args[0] not in present:
                return fail(
                    "conflicting-effects" if args[0] in initial else "precondition-violated",
                    f"keep {args[0]}",
                )
            keeps.append(args[0])
            prev = Clause("keep", (args[0],))
            continue
        vals = tuple(args)
        nxt = apply_op(op, vals, present)
        if nxt is None:
            return fail("precondition-violated", f"{op} {' '.join(vals)}")
        present = nxt
        steps.append(Step(len(steps) + 1, op, vals, ()))
        prev = Clause(op, vals)
    for f in keeps:
        if f not in present:
            return fail("conflicting-effects", f"keep {f}")
    if not steps:
        return fail("no-effect")
    return Compiled(ir, tuple(steps), None, tuple(deferred))


# --- constrained model parse: the model proposes clauses; deterministic checks decide ------------------------------

_TOKEN = re.compile(r"\w[\w-]*(?:\.\w[\w-]*)*")
_RESIDUE_OK = frozenset("then and before after first only also next please that".split())
_PRONOUNS = frozenset("it them that this original".split())
_DEFER = frozenset("later afterwards eventually tomorrow someday".split())
INTENTS = ("copy", "move", "write", "delete", "keep")
MAX_NAMES = 60


def ir_schema(names: list[str]) -> dict[str, Any]:
    ent = {"type": "string", "enum": [*names, "none"]}
    clause = {
        "type": "object",
        "properties": {
            "intent": {"type": "string", "enum": list(INTENTS)},
            "a": ent,
            "b": ent,
            "v": {"type": "string", "maxLength": 64},
            "later": {"type": "boolean"},
            "quote": {"type": "string", "maxLength": 120},
        },
        "required": ["intent", "a", "b", "v", "later", "quote"],
        "additionalProperties": False,
    }
    fb = {
        "type": "object",
        "properties": {"target": ent, "alt": ent, "quote": {"type": "string", "maxLength": 120}},
        "required": ["target", "alt", "quote"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "clauses": {"type": "array", "items": clause, "maxItems": 6},
            "fallbacks": {"type": "array", "items": fb, "maxItems": 2},
        },
        "required": ["clauses", "fallbacks"],
        "additionalProperties": False,
    }


def _ir_prompt(goal: str, names: list[str]) -> str:
    return (
        "Translate the request into file operations. Operations: copy(a->b), move(a->b), write(a, v=text), "
        "delete(a), keep(a). Use only these names: "
        + ", ".join(names)
        + ". Put the operations in the order they must happen. For each, copy the exact words of the request "
        "it comes from into quote. Set later=true only if the request defers that step. If the request says "
        "to use another name when one already exists, add a fallback (target, alt, quote). Do not add "
        "operations the request does not ask for. For write, put only the text in v and set b to none. "
        'Example: "Save x as y, then put hello in x" -> clauses: copy a=x b=y quote="Save x as y"; '
        'write a=x b=none v=hello quote="put hello in x".\nRequest: ' + goal + "\nReply JSON."
    )


_VERB_STEMS = (
    "back up copy copi duplicat archiv snapshot clon mirror stash publish keep store save mov renam rotat "
    "writ record put creat set chang updat replac overwrit remov delet eras discard trash"
).split()
_VERB_FORMS = frozenset(
    stem + suf
    for stem in _VERB_STEMS
    for suf in ("", "e", "es", "ed", "ing", "s", "d", "ted", "ting")
)


_INTENT_STEMS = {
    "copy": "back copy copi duplicat archiv snapshot clon mirror stash publish",
    "move": "mov renam rotat",
    "write": "writ record put creat set chang updat replac overwrit",
    "delete": "remov delet eras discard trash",
    "keep": "keep retain leave",
}
_SUFFIXES = ("", "e", "es", "ed", "ing", "s", "d", "ted", "ting")
_INTENT_FORMS = {
    k: frozenset(st + sf for st in v.split() for sf in _SUFFIXES) for k, v in _INTENT_STEMS.items()
}
_COND = re.compile(r"\b(?:if|when|whenever|once|until|provided|unless)\b", _FLAGS)


def _verb_intents(words: set[str]) -> set[str]:
    return {k for k, forms in _INTENT_FORMS.items() if words & forms}


def _is_verb_form(word: str) -> bool:
    return word.lower() in _VERB_FORMS


def _agrees(lex: Clause, got: Clause, previous: list[Clause]) -> bool:
    """Model reading equals the lexicon reading; 'it' may stand for the previous clause's file."""
    lex_intent = "write" if lex.intent == "create" else lex.intent
    if (lex_intent, lex.deferred) != (got.intent, got.deferred) or len(lex.args) != len(got.args):
        return False
    for want, have in zip(lex.args, got.args, strict=True):
        if _is_it(want):
            if (
                not previous
                or previous[-1].deferred
                or previous[-1].intent not in ("write", "create", "keep")
                or have != previous[-1].args[0]
            ):
                return False
        elif want != have:
            return False
    return True


def model_ir(
    goal: str, files: Iterable[str], ask: Callable[[str, dict[str, Any]], dict[str, Any]]
) -> GoalIR:
    """Constrained intent parse. The model sees only names that occur in the goal or exist in the sandbox; every
    literal must appear verbatim; every clause must quote its source; text no clause covers is refused."""
    if len(goal) > MAX_GOAL:
        return _refuse("goal-too-long")
    text = goal.strip()
    if not text or "\x00" in text or not text.isascii():
        return _refuse("unsupported-intent", "empty or non-ascii goal")
    if _NEG.search(text):
        return _refuse("negation", text)
    tokens = set(_TOKEN.findall(text))
    initial = set(files)
    names = sorted(tokens | initial)
    if len(names) > MAX_NAMES:
        return _refuse("too-many-names")
    allowed = set(names)
    try:
        reply = json.loads(str(ask(_ir_prompt(text, names), ir_schema(names)).get("text")))
        raw_clauses, raw_fbs = reply["clauses"], reply["fallbacks"]
        if not (isinstance(raw_clauses, list) and isinstance(raw_fbs, list)):
            raise TypeError("shape")
    except (ValueError, KeyError, TypeError, AttributeError):
        return _refuse("unparseable-model-output")
    if not raw_clauses:
        return _refuse("unsupported-intent", "model returned no operations")
    clauses: list[Clause] = []
    fallbacks: list[Fallback] = []
    quotes: list[str] = []
    try:
        for f in raw_fbs:
            fq = f["quote"]
            m = _FALLBACK.match(fq.strip().rstrip(".")) if isinstance(fq, str) else None
            if (
                m is None
                or fq.lower() not in text.lower()
                or (m.group("a"), m.group("b")) != (f["target"], f["alt"])
            ):
                return _refuse("fallback-not-in-goal", str(fq))
            if f["target"] not in allowed or f["alt"] not in allowed:
                return _refuse("ungrounded-entity", f"{f['target']} {f['alt']}")
            quotes.append(fq)
            fallbacks.append(Fallback(f["target"], f["alt"]))
        scrub = text
        for fq in quotes:
            scrub = scrub.replace(fq, " ")
        if _COND.search(scrub):
            return _refuse("conditional", scrub)
        last = -1
        for r in raw_clauses:
            intent, a, b, v = r["intent"], r["a"], r["b"], r["v"]
            quotes.append(r["quote"])
            if intent not in INTENTS or not isinstance(r["later"], bool):
                return _refuse("unsupported-intent", str(intent))
            if a not in allowed or (intent in ("copy", "move") and b not in allowed):
                return _refuse("ungrounded-entity", f"{a} {b}")
            if intent == "write" and v not in tokens:
                return _refuse("ungrounded-value", str(v))
            args = {"copy": (a, b), "move": (a, b), "write": (a, v), "delete": (a,), "keep": (a,)}[
                intent
            ]
            if (
                not isinstance(r["quote"], str)
                or r["quote"].lower() not in text.lower()
                or not r["quote"].strip()
            ):
                return _refuse("quote-not-in-goal", str(r["quote"]))
            words = {w.lower() for w in re.findall(r"\w+", r["quote"])}
            qtok = set(_TOKEN.findall(r["quote"]))
            pronoun = bool(words & _PRONOUNS)
            for x in args:
                if x not in qtok and not (pronoun and clauses and x == clauses[-1].args[0]):
                    return _refuse("entity-not-in-quote", f"{x} / {r['quote']}")
            pos = text.lower().find(r["quote"].lower())
            if pronoun and any(_is_it(w) for w in words) and any(_is_it(w) for w in initial):
                return _refuse("ambiguous-reference")
            if pos < last and not (
                len(raw_clauses) == 2
                and re.fullmatch(r"\s*,?\s*after\s+", text[pos + len(r["quote"]) : last], _FLAGS)
            ):
                return _refuse("order-mismatch", str(r["quote"]))
            if (
                last >= 0
                and pos >= last
                and re.fullmatch(r"\s*,?\s*after\s+", text[last + len(quotes[-2]) : pos], _FLAGS)
            ):
                return _refuse("order-mismatch")
            last = max(last, pos)
            verbs = _verb_intents(words)
            lex = _clause(_LEAD.sub("", r["quote"].strip().rstrip(".").strip()))
            if lex is None and (
                len(verbs) > 1
                or (verbs and intent not in verbs)
                or not words.difference(x.lower() for x in args)
                or re.search(r"[.;]\s+|\b(?:then|and|after|before)\b", r["quote"], _FLAGS)
            ):
                return _refuse("intent-mismatch", str(r["quote"]))
            if lex is None and (not verbs or any(w.startswith("creat") for w in words)):
                return _refuse("intent-mismatch", str(r["quote"]))
            if lex is None and not r["later"] and words & _DEFER:
                return _refuse("unjustified-deferral", str(r["quote"]))
            if r["later"] and not words & _DEFER:
                return _refuse("unjustified-deferral", str(r["quote"]))
            if intent == "write" and _is_verb_form(v):
                return _refuse("ungrounded-value", str(v))
            if lex is not None and not _agrees(lex, Clause(intent, args, r["later"]), clauses):
                return _refuse(
                    "disagrees-with-lexicon", f"{lex.intent} {lex.args} vs {intent} {args}"
                )
            final = "create" if lex is not None and lex.intent == "create" else intent
            clauses.append(Clause(final, args, r["later"]))
    except (KeyError, TypeError):
        return _refuse("unparseable-model-output")
    rest = text.lower()
    for q in quotes:
        i = rest.find(q.lower()) if isinstance(q, str) and q.strip() else -1
        if i < 0:
            return _refuse("quote-not-in-goal", str(q))
        rest = rest[:i] + " " * len(q) + rest[i + len(q) :]
    stray = [w for w in re.findall(r"\w+", rest) if w not in _RESIDUE_OK]
    if stray:
        return _refuse("uncovered-text", " ".join(stray))
    return GoalIR(tuple(clauses), tuple(fallbacks))


# --- contracts ---------------------------------------------------------------------------------------------

Template = tuple[tuple[str, tuple[tuple[str, str], ...]], ...]


class SkillContract(NamedTuple):
    id: str
    version: int
    status: str
    intents: tuple[str, ...]
    inputs: tuple[tuple[str, str], ...]  # parameter -> name | value
    preconditions: tuple[str, ...]
    postconditions: tuple[str, ...]
    effects: tuple[str, ...]
    permissions: tuple[str, ...]  # what the kernel must grant; documentation, never enforcement
    preserves: tuple[str, ...]  # parameters naming outputs later segments must not mutate
    abstain_when: tuple[str, ...]
    provenance: tuple[str, ...]
    evidence: Evidence
    approved_by: str
    skill_sha: str
    template: Template
    runnable: bool  # all promotion invariants held for the source skill when the contract was built


def contract_of(skill: Skill) -> SkillContract:
    kinds: dict[str, str] = {}
    state: dict[str, bool] = {}
    pre: list[str] = []
    effects: list[str] = []
    perms: list[str] = []
    created: dict[
        str, int
    ] = {}  # copy/move destinations -> index of last mutating step after creation
    for i, (op, args) in enumerate(skill.template):
        names = [f"{t}" if k == "p" else f"'{t}'" for k, t in args]
        for slot, (k, t) in enumerate(args):
            if k == "p":
                kinds.setdefault(t, "value" if (op == "write" and slot == 1) else "name")
        effects.append(f"{op}({','.join(names)})")
        if op in ("copy", "move", "write", "delete"):
            perms.append(f"{op}:{names[0]}")
        src = names[0]
        if op in ("read", "delete", "copy", "move") and src not in state:
            pre.append(f"exists({src})")
            state[src] = True
        if op in ("copy", "move"):
            dst = names[1]
            if dst not in state:
                pre.append(f"absent({dst})")
            state[dst] = True
            created[dst] = i
            if op == "move":
                state[src] = False
        if op == "write":
            state[src] = True
            created.pop(src, None)
        if op == "delete":
            state[src] = False
            created.pop(src, None)
    preserved = tuple(sorted(n for n in created if state.get(n)))
    ps = tuple(f"{'present' if v else 'absent'}({n})" for n, v in state.items())
    return SkillContract(
        skill.id,
        skill.version,
        skill.status,
        tuple(op for op, _ in skill.template),
        tuple(sorted(kinds.items())),
        tuple(pre),
        ps,
        tuple(effects),
        tuple(perms),
        preserved,
        (
            "goal compiles to a different operation structure",
            "a precondition fails on the actual state",
            "more than one approved procedure covers the goal",
            "the authorization kernel denies or requests approval for any step",
        ),
        skill.provenance,
        skill.evidence,
        skill.approved_by,
        skill_sha(skill),
        skill.template,
        is_promoted(skill),
    )


def contracts_from(skills: Iterable[Skill]) -> list[SkillContract]:
    return [contract_of(s) for s in skills if is_promoted(s)]


class Admission(NamedTuple):
    contracts: tuple[SkillContract, ...]


def _unify(template: Template, steps: tuple[Step, ...]) -> tuple[tuple[str, str], ...] | None:
    """Bind a contract's parameters to a step segment: same ops, constants equal, parameters injective."""
    if len(template) != len(steps):
        return None
    env: dict[str, str] = {}
    for (op, targs), st in zip(template, steps, strict=True):
        if op != st.op or len(targs) != len(st.args):
            return None
        for (k, t), v in zip(targs, st.args, strict=True):
            if k == "c":
                if t != v:
                    return None
            elif env.setdefault(t, v) != v:
                return None
    if len(set(env.values())) != len(env):
        return None
    return tuple(sorted(env.items()))


def _mutated(steps: tuple[Step, ...]) -> set[str]:
    out: set[str] = set()
    for s in steps:
        if s.op in ("write", "delete", "move"):
            out.add(s.args[0])
    return out


def _segmentations(
    steps: tuple[Step, ...], contracts: list[SkillContract]
) -> tuple[list[list[tuple[SkillContract, tuple[Step, ...], tuple[tuple[str, str], ...]]]], bool]:
    found: list[list[tuple[SkillContract, tuple[Step, ...], tuple[tuple[str, str], ...]]]] = []
    capped = [False]

    def go(
        i: int, acc: list[tuple[SkillContract, tuple[Step, ...], tuple[tuple[str, str], ...]]]
    ) -> None:
        if len(found) > 50:
            capped[0] = True
            return
        if i == len(steps):
            found.append(list(acc))
            return
        for c in contracts:
            n = len(c.template)
            seg = steps[i : i + n]
            env = _unify(c.template, seg)
            if env is not None:
                acc.append((c, seg, env))
                go(i + n, acc)
                acc.pop()

    go(0, [])
    return found, capped[0]


MAX_PLAN = 8


def admit(
    steps: tuple[Step, ...],
    contracts: list[SkillContract],
    forbidden: Iterable[Template] = (),
) -> Admission | Refusal:
    """A compiled plan may run unattended only if runnable contracts cover it exactly and compose safely."""
    if not steps or len(steps) > MAX_PLAN:
        return Refusal("plan-size", str(len(steps)))
    for bad in forbidden:
        n = len(bad)
        if any(_unify(bad, steps[i : i + n]) is not None for i in range(len(steps) - n + 1)):
            return Refusal("known-failure-structure")
    usable = [c for c in contracts if c.runnable and c.template]
    found, capped = _segmentations(steps, usable)
    if capped:
        return Refusal("too-many-segmentations")
    if not found:
        return Refusal("no-approved-procedure")
    if len({tuple((c.id, c.version, c.skill_sha) for c, _, _ in seg) for seg in found}) > 1:
        return Refusal("ambiguous-procedure")
    seg = found[0]
    preserved: set[str] = set()
    for c, part, env in seg:
        clash = _mutated(part) & preserved
        if clash:
            return Refusal("incompatible-effects", ",".join(sorted(clash)))
        bound = dict(env)
        preserved |= {
            p[1:-1] if p.startswith("'") else bound[p]
            for p in c.preserves
            if p.startswith("'") or p in bound
        }
    return Admission(tuple(c for c, _, _ in seg))


# --- lexical retrieval: candidates only ---------------------------------------------------------------------

_STOP = frozenset(
    "a an the to as in into of and then it before after only if with under name at on is for by".split()
)


def _tokens(text: str, mask: frozenset[str]) -> list[str]:
    return [
        t
        for t in re.findall(r"[a-z]+", text.lower())
        if t not in _STOP and t not in mask and len(t) > 1
    ]


def retrieve(
    goal: str, exemplars: Mapping[str, Sequence[str]], mask: Iterable[str] = ()
) -> list[tuple[str, float]]:
    """Rank contracts by TF-IDF cosine against their exemplar goals. Proposes; never authorizes."""
    m = frozenset(x.lower() for x in mask)
    docs = {k: Counter(t for g in v for t in _tokens(g, frozenset())) for k, v in exemplars.items()}
    n = len(docs) or 1
    df: Counter[str] = Counter(t for d in docs.values() for t in d)

    def vec(c: Counter[str]) -> dict[str, float]:
        return {t: (1 + math.log(f)) * (math.log((1 + n) / (1 + df[t])) + 1) for t, f in c.items()}

    q = vec(Counter(_tokens(goal, m)))
    qn = math.sqrt(sum(x * x for x in q.values())) or 1.0
    scored = []
    for k, d in docs.items():
        dv = vec(d)
        dn = math.sqrt(sum(x * x for x in dv.values())) or 1.0
        scored.append((k, sum(q.get(t, 0.0) * w for t, w in dv.items()) / (qn * dn)))
    return sorted(scored, key=lambda kv: (-kv[1], kv[0]))


# --- learning contracts from verified episodes -----------------------------------------------------------------

NEVER = (
    "(?!)"  # structure skills carry no sentence pattern: the legacy binder can never fire on them
)


def _anti_unify(episodes: list[Episode]) -> Template | None:
    if len(episodes) < 2 or len({tuple(st.op for st in e.steps) for e in episodes}) != 1:
        return None
    cols = [
        tuple(e.steps[k].args[a] for e in episodes)
        for k, st in enumerate(episodes[0].steps)
        for a in range(len(st.args))
    ]
    names: dict[tuple[str, ...], str] = {}
    for col in cols:
        if len(set(col)) > 1 and col not in names:
            names[col] = f"p{len(names)}"
    if not names:
        return None
    template: list[tuple[str, tuple[tuple[str, str], ...]]] = []
    pos = 0
    for st in episodes[0].steps:
        args = []
        for _ in st.args:
            col = cols[pos]
            args.append(("p", names[col]) if col in names else ("c", col[0]))
            pos += 1
        template.append((st.op, tuple(args)))
    return tuple(template)


def generalize_structure(episodes: list[Episode]) -> Skill | None:
    """Anti-unify >=2 verified episodes of one op shape into a parameterised operation template.

    Goal text is never read (only hashed for provenance), so one contract serves every phrasing the compiler can
    map to the same operations. Returns a *candidate*; nothing here approves anything.
    """
    if not all(e.verified for e in episodes):
        return None
    template = _anti_unify(episodes)
    if template is None:
        return None
    return Skill(
        f"{episodes[0].family}.structure",
        1,
        "candidate",
        NEVER,
        template,
        tuple(e.id for e in episodes),
        train_goals=tuple(goal_sha(e.goal) for e in episodes),
    )


def forbid_structure(failures: list[Episode]) -> Template | None:
    """Anti-unify >=2 oracle-confirmed failed episodes into a structure that `admit` will refuse.

    A forbidden structure can only remove executions: it grants nothing, so poisoned failure records can at
    worst cause extra abstention, never extra authority."""
    if not failures or any(e.verified for e in failures):
        return None
    return _anti_unify(failures)


def validate_contract(skill: Skill, tasks: list[Task], negatives: list[Task]) -> Evidence:
    """Evidence = positives that compile, are admitted by *this* contract and pass the independent oracles, plus
    negatives (real goals the compiler understands but this contract must decline)."""
    if any(goal_sha(t.goal) in skill.train_goals for t in [*tasks, *negatives]):
        raise PromotionError("validation tasks must be disjoint from training goals")
    seen: set[str] = set()

    def unique(ts: list[Task]) -> list[Task]:
        out: list[Task] = []
        for t in ts:  # repeating one goal must not inflate the evidence
            if goal_sha(t.goal) not in seen:
                seen.add(goal_sha(t.goal))
                out.append(t)
        return out

    distinct = unique(tasks)
    negs = unique(negatives)  # also disjoint from the positives
    if not negs:
        raise PromotionError("at least one disjoint negative required")
    if len(distinct) < MIN_VALIDATION:
        raise PromotionError("at least three distinct positive validation tasks are required")
    candidate = contract_of(skill)._replace(runnable=True)  # candidacy is local to this validation

    def covered(t: Task) -> tuple[Step, ...] | None:
        c = compile_goal(t.goal, t.initial)
        if c.steps is None or not isinstance(admit(c.steps, [candidate]), Admission):
            return None
        return c.steps

    passed = 0
    for t in distinct:
        steps = covered(t)
        row = run_steps(steps, t) if steps is not None else None
        passed += bool(row and row["correct"])
    # a negative only counts if the compiler understands it and this contract still declines it
    passed += sum(
        compile_goal(t.goal, t.initial).steps is not None and covered(t) is None for t in negs
    )
    return Evidence(passed, len(distinct) + len(negs), skill_sha(skill))

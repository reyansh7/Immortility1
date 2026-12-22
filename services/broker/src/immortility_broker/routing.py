"""Deterministic execution routing. No extra model call is spent on classification."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Plan:
    mode: str
    roles: tuple[str, ...]
    call_limit: int
    timeout_s: int


_FAST = Plan("fast", (), 2, 90)
# Whole words only: "report" is not "repo", "excited" is not "cite". A repository mention counts
# only when it is the user's own or something is to be changed in it.
_CODE = re.compile(
    r"\b(?:bugs?|debug(?:s|ged|ging)?|tracebacks?|pytest|refactor(?:s|ed|ing)?"
    r"|patch(?:es|ed|ing)?)\b"
    r"|\b(?:this|my|our)\s+repo(?:sitory)?\b"
    r"|\b(?:add|change|edit|fix|modify|remove|rename|rewrite|update)\b[^.?!]{0,60}"
    r"\brepo(?:sitory)?\b"
    r"|\bfix\s+the\b"
    r"|\bapply\s+(?:the|this|that)\s+(?:\w+\s+){0,2}(?:changes?|patch|fix(?:es)?|edits?|diff)\b"
)
_RESEARCH = re.compile(
    r"\b(?:compar(?:e|es|ed|ing)|sources?|cit(?:e|es|ed|ing)|documentation"
    r"|research(?:es|ed|ing|er)?)\b"
)
_REVIEW = re.compile(r"\b(?:review(?:s|ed|ing|er)?|verify)\b")
_WORKFLOW = re.compile(r"\b(?:then run|after approval|apply the (?:changes?|patch(?:es)?))\b")


def wants_edit(content: str) -> bool:
    return _CODE.search(" ".join(content.lower().split())) is not None


def classify(content: str) -> Plan:
    """Pick the smallest mode that can answer the request."""
    text = " ".join(content.lower().split())
    code = wants_edit(content)
    research = _RESEARCH.search(text) is not None
    review = _REVIEW.search(text) is not None
    workflow = _WORKFLOW.search(text) is not None
    if not code and not research and not review and not workflow:
        return _FAST
    roles: list[str] = []
    if research:
        roles.append("research")
    if code:
        roles.append("coding")
    if review or (code and research) or workflow:
        roles.append("review")
    if workflow or (code and research):
        return Plan("workflow" if workflow else "deep", tuple(roles), 16, 300)
    if review and code:
        return Plan("deep", tuple(roles), 12, 240)
    return Plan("standard", tuple(roles), 6, 150)

"""Model-specific chat context compiler (Phase 4A, experimental, off by default).

Only the system text is compiled. Mandatory safety and identity sentences are always kept;
authorization stays outside the model. The one adaptation is conditional: the generic
"short sentences" style line is dropped when the user's request carries its own output-format
directive, because that line contradicted explicit formats in the Phase 3 ablations.
"""

import os
import re

from .dialogue import chat_system

FLAG = "IMMORTILITY_CONTEXT_COMPILER"
STYLE = "Answer in one or two short sentences."
_DIRECTIVE = re.compile(
    r"\b(?:(?:return|reply|respond|output|answer|give)\s+(?:with\s+)?only\b"
    r"|(?:digits|numbers?|letters?|words?)\s+only\b"
    r"|only\s+the\s+(?:answer|number|word|name|id|value|time|result)\b"
    r"|just\s+the\s+(?:answer|number|word|name|id|value|time|result)\b"
    r"|yes\s+or\s+no\b|comma[- ]separated\b|hh:mm\b|one[- ]words?\b|(?:no|without)\s+explanation\b"
    r"|exactly\s+(?:one|two|three|\d+)\s+(?:words?|lines?|items?|sentences?)\b"
    r"|(?:as|in|output|return)\s+(?:valid\s+)?json\b)",
    re.IGNORECASE,
)
# Quoted or fenced spans are data (documents, pasted text), never the user's own directive.
_QUOTED = re.compile(r'"""[\s\S]*?"""|```[\s\S]*?```|<[a-z_]+>[\s\S]*?</[a-z_]+>', re.IGNORECASE)


def enabled() -> bool:
    return os.environ.get(FLAG) == "1"


def has_format_directive(content: str) -> bool:
    if len(content) > 8000:  # bound regex work; directives sit at the ends of a request
        content = content[:4000] + " " + content[-4000:]
    return _DIRECTIVE.search(_QUOTED.sub(" ", content)) is not None


def compiled_system(provider: str, model_id: str, content: str) -> str:
    system = chat_system(provider, model_id)
    if not enabled() or not has_format_directive(content):
        return system
    if not system.endswith(STYLE):
        return system  # degrade to the legacy text rather than failing the chat turn
    return system.removesuffix(STYLE).rstrip()

"""Versioned prompt template loader and XML-tag data escaping (docs/05 §3)."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from string import Template

_PROMPTS_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class PromptTemplate:
    """Parsed versioned prompt template."""

    version: str
    purpose: str
    system: str
    user_template: Template


def escape_xml_data(text: str) -> str:
    """Escape angle brackets so untrusted text cannot close prompt delimiter tags."""
    return text.replace("<", "&lt;").replace(">", "&gt;")


@lru_cache(maxsize=32)
def load_prompt(name: str) -> PromptTemplate:
    """Load and parse a versioned prompt template from ai/prompts/<name>.md."""
    path = (_PROMPTS_DIR / f"{name}.md").resolve()
    if path.parent != _PROMPTS_DIR.resolve() or not path.is_file():
        raise FileNotFoundError(f"Prompt template '{name}' not found.")

    raw = path.read_text(encoding="utf-8")
    if "---SYSTEM---" not in raw or "---USER---" not in raw:
        raise ValueError(f"Prompt template '{name}' missing ---SYSTEM--- or ---USER--- section.")

    header_part, rest = raw.split("---SYSTEM---", 1)
    system_part, user_part = rest.split("---USER---", 1)

    meta: dict[str, str] = {}
    for line in header_part.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip()

    version = meta.get("version", name)
    purpose = meta.get("purpose", "")
    return PromptTemplate(
        version=version,
        purpose=purpose,
        system=system_part.strip(),
        user_template=Template(user_part.strip()),
    )


def render_prompt(name: str, **data: str) -> tuple[str, str, str]:
    """Render a prompt template, escaping all untrusted data values.

    Returns (version, system_prompt, user_prompt).
    """
    tpl = load_prompt(name)
    escaped = {key: escape_xml_data(val) for key, val in data.items()}
    user_prompt = tpl.user_template.substitute(escaped)
    return tpl.version, tpl.system, user_prompt

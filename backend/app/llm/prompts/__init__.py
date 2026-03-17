"""Jinja-backed prompt loader.

Prompts live alongside this file as `.md` templates so they can use the
full Jinja syntax (conditionals, loops, escaping) and stay readable in a
diff. We deliberately reload templates on every render rather than
caching the `Environment` between processes — prompts are small, the
rendering cost is negligible, and a hot reload during development is
worth the trivial overhead.

`render_prompt("denial_explain", retrieved=[...], request=...)` returns
the fully-rendered string ready to hand to LLMGateway.complete.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

_PROMPTS_DIR = Path(__file__).parent


def _build_env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(_PROMPTS_DIR)),
        autoescape=select_autoescape(disabled_extensions=("md",), default=False),
        undefined=StrictUndefined,  # surface missing template vars instead of silently rendering ""
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=False,
    )


def render_prompt(name: str, /, **context: Any) -> str:
    """Render `prompts/<name>.md` with the given Jinja context.

    Raises `jinja2.TemplateNotFound` if the file is missing and
    `jinja2.UndefinedError` if the template references a variable the
    caller didn't pass — both are programmer errors, so we let them
    propagate instead of papering over them.
    """
    env = _build_env()
    template = env.get_template(f"{name}.md")
    return template.render(**context)


__all__ = ["render_prompt"]

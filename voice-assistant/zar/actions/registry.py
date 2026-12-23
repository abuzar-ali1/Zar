"""The fixed list of things Zar is allowed to do.

Every action is declared with @action. Zar's brain can only pick from this
list. Actions marked `confirm=` make Zar ask you out loud (and check your
voice again) before running.
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any, Callable

ACTIONS: dict[str, "Action"] = {}

_PY_TO_JSON = {str: "string", int: "integer", float: "number", bool: "boolean"}


@dataclass
class Action:
    name: str
    description: str
    func: Callable[..., Any]
    schema: dict
    confirm: Callable[[dict], str | None] | None = None
    params_doc: dict = field(default_factory=dict)

    def tool_definition(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.schema,
            "strict": True,
        }


def action(description: str, confirm: str | Callable[[dict], str | None] | None = None,
           enums: dict[str, list[str]] | None = None, docs: dict[str, str] | None = None):
    """Register a function as an action. Parameters become the tool's inputs."""
    enums = enums or {}
    docs = docs or {}

    def wrap(func):
        sig = inspect.signature(func)
        props, required = {}, []
        for pname, p in sig.parameters.items():
            if pname == "ctx":
                continue
            jtype = _PY_TO_JSON.get(p.annotation if not isinstance(p.annotation, str) else
                                    {"str": str, "int": int, "float": float, "bool": bool}[p.annotation],
                                    "string")
            prop: dict = {"type": jtype}
            if pname in enums:
                prop["enum"] = enums[pname]
            if pname in docs:
                prop["description"] = docs[pname]
            props[pname] = prop
            required.append(pname)  # strict mode: every field is required
        schema = {"type": "object", "properties": props, "required": required,
                  "additionalProperties": False}
        if isinstance(confirm, str):
            confirm_fn = lambda args, q=confirm: q.format(**args)  # noqa: E731
        else:
            confirm_fn = confirm
        ACTIONS[func.__name__] = Action(func.__name__, description, func, schema, confirm_fn)
        return func

    return wrap

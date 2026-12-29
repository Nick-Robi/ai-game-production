import hashlib
import inspect
import marshal
from typing import Any, Callable


def builder_identity(builder: Callable, version: str | None) -> dict[str, Any] | None:
    if version:
        return {"version": version}
    if not inspect.isfunction(builder):
        return None
    closure = inspect.getclosurevars(builder)
    inputs = dict(closure.nonlocals)
    for key, value in closure.globals.items():
        if inspect.isfunction(value):
            inputs[key] = hashlib.sha256(marshal.dumps(value.__code__)).hexdigest()
        elif not inspect.ismodule(value):
            inputs[key] = value
    return {
        "implementation": hashlib.sha256(marshal.dumps(builder.__code__)).hexdigest(),
        "inputs": inputs,
        "defaults": builder.__defaults__,
        "keyword_defaults": builder.__kwdefaults__,
    }

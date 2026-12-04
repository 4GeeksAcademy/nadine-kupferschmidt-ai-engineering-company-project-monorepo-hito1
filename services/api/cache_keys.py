from typing import Any

from fastapi import Request


# No se usan args ni kwargs: incluyen la session de la base, que cambia en cada petición y nunca coincidiría.
def shared_key_builder(
    func,
    namespace: str = "",
    *,
    request: Request | None = None,
    response: Any = None,
    args: tuple = (),
    kwargs: dict | None = None,
) -> str:
    return f"{namespace}:{func.__name__}:{request.url.query}"

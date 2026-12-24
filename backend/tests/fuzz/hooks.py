"""Schemathesis hooks for the api-fuzz job: customers must be refused on staff operations.

Loaded with SCHEMATHESIS_HOOKS=tests.fuzz.hooks. The staff operations come from the
routes themselves, not from a list kept by hand.
"""

import inspect
import re
from collections.abc import Iterator
from typing import Any

import schemathesis
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute

from tori import admin, journal
from tori.main import app

customers = {"alice", "bob"}  # tests/fuzz/auth.json
guards = {admin.operator, admin.administrator, journal.administrator}
# Role checks made inside an endpoint instead of in a dependency.
inline_guard = re.compile(
    r"staff_user\(|admin_setting\(|not person\.operator|person\.role != \"admin\""
)
# Refused before any data is read: no role (401, 403), or a request the route cannot
# take at all (unparsable body 400, wrong method 405, body size 413, media type 415, 422).
refusals = {400, 401, 403, 405, 413, 415, 422}


def routes(items: list[Any], prefix: str = "") -> Iterator[tuple[str, APIRoute]]:
    # The same walk as tests/test_admin_routes.py; FastAPI keeps included routers nested.
    for item in items:
        if isinstance(item, APIRoute):
            yield prefix + item.path, item
        elif router := getattr(item, "original_router", None):
            context = getattr(item, "include_context", None)
            yield from routes(router.routes, prefix + getattr(context, "prefix", ""))


def guarded(dependant: Dependant) -> bool:
    return dependant.call in guards or any(map(guarded, dependant.dependencies))


def staff_operations() -> set[str]:
    found = set()
    for path, route in routes(app.routes):
        if (
            "/admin/" in path
            or guarded(route.dependant)
            or inline_guard.search(inspect.getsource(route.endpoint))
        ):
            found |= {f"{method} {path}" for method in route.methods or ()}
    return found


staff_only = staff_operations()


@schemathesis.check
def customer_refused_on_staff_operation(ctx: Any, response: Any, case: Any) -> None:
    if case.auth_identity not in customers or case.operation.label not in staff_only:
        return
    if response.status_code not in refusals:
        raise AssertionError(
            f"{case.auth_identity} (customer) got {response.status_code} "
            f"on staff operation {case.operation.label}"
        )

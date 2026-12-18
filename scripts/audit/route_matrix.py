"""Read-only audit helper: prints every route with its auth dependency. Does not connect to DB."""
import sys
from fastapi.routing import APIRoute
from app.main import app
from app.core import security

def walk(dep, acc):
    c = dep.call
    if c is not None:
        name = getattr(c, "__name__", "")
        if name == "_checker" and c.__closure__:
            vals = [cell.cell_contents for cell in c.__closure__]
            perm = [v for v in vals if hasattr(v, "value") and isinstance(v.value, str) and ":" in v.value]
            ps = [v for v in vals if isinstance(v, bool)]
            acc.append(f"require({perm[0].value if perm else '?'}{',scoped' if (ps and ps[0]) else ''})")
        elif name in ("get_current_session", "get_current_user"):
            acc.append("session")
        elif name and name not in ("get_db",) and "auth" in (getattr(c, "__module__", "") or "") or name.startswith(("require","_staff","_customer","staff","customer","_portal")):
            acc.append(name)
    for d in dep.dependencies:
        walk(d, acc)

def flat(routes, prefix=""):
    for r in routes:
        if isinstance(r, APIRoute):
            yield prefix, r
        elif hasattr(r, "original_router"):
            ir = r.original_router
            pre = getattr(r, "prefix", "") or ""
            yield from flat(ir.routes, prefix + pre)
        elif hasattr(r, "routes"):
            yield from flat(r.routes, prefix)

rows = []
for prefix, r in flat(app.routes):
    if True:
        acc = []
        walk(r.dependant, acc)
        rows.append((prefix + r.path, ",".join(sorted(r.methods - {"HEAD", "OPTIONS"})), ";".join(dict.fromkeys(acc)) or "PUBLIC/NONE", r.endpoint.__module__.split("app.")[-1] + ":" + str(r.endpoint.__code__.co_firstlineno)))
for p, m, a, e in sorted(rows):
    print(f"{m:7} {p:70} {a:60} {e}")
print(len(rows), "routes", file=sys.stderr)

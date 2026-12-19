"""Job-local opt-ins. Qt worker threads never mutate global engine settings."""

from contextvars import ContextVar
from contextlib import contextmanager
from functools import wraps

zero = ContextVar("bathyassist_allow_zero", default=False)
local = ContextVar("bathyassist_inside_only", default=False)


@contextmanager
def scope(allow=False, inside=False):
    a = zero.set(allow)
    b = local.set(inside)
    try:
        yield
    finally:
        zero.reset(a)
        local.reset(b)


def scoped(fn):
    @wraps(fn)
    def call(*args, **kw):
        with scope(
            kw.pop("allow_zero", False), kw.pop("inside_only", False)
        ):
            return fn(*args, **kw)

    return call


# Local to a new surface computation. Never relax input validity checks.
contact_m = ContextVar("bathyassist_boundary_contact_m", default=0.0)


@contextmanager
def boundary_contact(tolerance_m):
    token = contact_m.set(tolerance_m)
    try:
        yield
    finally:
        contact_m.reset(token)

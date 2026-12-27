"""Minimal pytest shim so the test suite runs in a bare environment.

The repository's tests are written in pytest style. When pytest is installed
it is used unchanged; when it is not, this shim provides just enough of the
API (``pytest.mark.parametrize``, ``pytest.raises``, ``pytest.approx``,
``pytest.skip``) for the suite to run with ``python run_tests.py``.

This keeps the supplementary statistical and mapping code verifiable without
requiring the user to install anything.
"""

from __future__ import annotations

import math
import sys
import traceback
from collections.abc import Callable, Iterable
from typing import Any


class _Skip(Exception):
    pass


class _Approx:
    def __init__(self, expected: float, rel: float = 1e-6, abs_: float = 1e-12) -> None:
        self.expected = expected
        self.rel = rel
        self.abs = abs_

    def __eq__(self, other: Any) -> bool:
        try:
            return math.isclose(float(other), float(self.expected),
                                rel_tol=self.rel, abs_tol=self.abs)
        except (TypeError, ValueError):
            return False

    def __repr__(self) -> str:  # pragma: no cover
        return f"approx({self.expected})"


class _Raises:
    def __init__(self, expected: type[BaseException] | tuple, match: str | None = None) -> None:
        self.expected = expected
        self.match = match
        self.value: BaseException | None = None

    def __enter__(self) -> _Raises:
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is None:
            raise AssertionError(f"DID NOT RAISE {self.expected}")
        if not issubclass(exc_type, self.expected):
            return False
        self.value = exc
        if self.match is not None:
            import re
            if not re.search(self.match, str(exc)):
                raise AssertionError(f"pattern {self.match!r} not found in {exc!r}")
        return True


class _Mark:
    @staticmethod
    def parametrize(argnames: str, argvalues: Iterable[Any], **_: Any):
        names = [n.strip() for n in argnames.split(",") if n.strip()]

        def decorator(fn: Callable) -> Callable:
            cases = []
            for vals in argvalues:
                if len(names) == 1:
                    cases.append((vals,) if not isinstance(vals, tuple) else vals)
                else:
                    cases.append(tuple(vals))
            fn.__parametrize__ = (names, cases)  # type: ignore[attr-defined]
            return fn

        return decorator

    @staticmethod
    def skip(reason: str = "") -> None:
        raise _Skip(reason)

    def __getattr__(self, name: str):  # pragma: no cover - unknown marks
        def _noop(*a: Any, **k: Any):
            def deco(fn: Callable) -> Callable:
                return fn
            return deco if not (len(a) == 1 and callable(a[0])) else a[0]
        return _noop


def approx(expected: float, rel: float = 1e-6, abs: float = 1e-12) -> _Approx:
    return _Approx(expected, rel, abs)


def raises(expected: type[BaseException] | tuple, match: str | None = None) -> _Raises:
    return _Raises(expected, match)


def skip(reason: str = "") -> None:
    raise _Skip(reason)


mark = _Mark()


def install(*, force: bool = False) -> None:
    """Register this module as ``pytest`` when the real package is absent.

    The dependency-free runner passes ``force=True`` so that its shim semantics
    (``__parametrize__``) apply even if the real pytest package is installed;
    ``pytest -q`` uses the real package via ``conftest.py``.
    """
    if not force:
        if "pytest" in sys.modules:
            return
        try:
            import pytest  # noqa: F401
        except ImportError:
            pass
        else:
            return
    sys.modules["pytest"] = sys.modules[__name__]


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------

def run_module(module: Any, verbose: bool = True) -> tuple[int, int, int]:
    """Run every ``test_*`` function in ``module``.

    Returns ``(passed, failed, skipped)``.
    """
    passed = failed = skipped = 0
    names = [n for n in dir(module) if n.startswith("test_")]
    for name in sorted(names):
        fn = getattr(module, name)
        if not callable(fn):
            continue
        params = getattr(fn, "__parametrize__", None)
        cases: list[tuple] = [()] if params is None else list(params[1])
        pnames = [] if params is None else params[0]
        for case in cases:
            label = name + ("" if not pnames else "[" + ",".join(map(str, case)) + "]")
            kwargs = dict(zip(pnames, case, strict=False))
            try:
                fn(**kwargs)
                passed += 1
                if verbose:
                    print(f"  PASS {label}")
            except _Skip as e:
                skipped += 1
                if verbose:
                    print(f"  SKIP {label}: {e}")
            except Exception:
                failed += 1
                print(f"  FAIL {label}")
                traceback.print_exc()
    return passed, failed, skipped

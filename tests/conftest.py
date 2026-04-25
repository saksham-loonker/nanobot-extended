import asyncio
import importlib.util
import inspect

import pytest


_HAS_PYTEST_ASYNCIO = importlib.util.find_spec("pytest_asyncio") is not None


def pytest_addoption(parser) -> None:
    # Upstream config already declares asyncio_mode; register it locally so
    # pytest stays quiet even when pytest-asyncio is not installed.
    parser.addini("asyncio_mode", "Async test compatibility mode", default="auto")


def pytest_configure(config) -> None:
    config.addinivalue_line(
        "markers",
        "asyncio: run an async test function with the built-in compatibility loop",
    )


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem):
    if _HAS_PYTEST_ASYNCIO:
        return None

    testfunction = pyfuncitem.obj
    if not inspect.iscoroutinefunction(testfunction):
        return None

    kwargs = {
        name: pyfuncitem.funcargs[name]
        for name in pyfuncitem._fixtureinfo.argnames
    }
    asyncio.run(testfunction(**kwargs))
    return True

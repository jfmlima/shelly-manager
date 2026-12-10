"""
Common Click utilities, decorators, and options.
"""

import asyncio
import inspect
import sys
from collections.abc import Callable
from functools import wraps
from typing import Any

import click
from core.domain.value_objects.scan_request import ScanRequest
from pydantic import ValidationError
from rich.markup import escape

from ..exceptions import OperationCancelledError, exit_code_for
from ..presentation.styles import Messages

NO_TARGETS = "No targets specified. Provide device IPs, ranges, or CIDR."


def common_options(func: Callable) -> Callable:

    @click.option(
        "--timeout", type=float, default=3.0, help="Request timeout in seconds"
    )
    @click.option("--workers", type=int, default=50, help="Maximum concurrent workers")
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return func(*args, **kwargs)

    return wrapper


def device_targeting_options(func: Callable) -> Callable:

    @click.option(
        "--target",
        "-t",
        "targets_opt",
        multiple=True,
        help="Specific device IPs, ranges, or CIDR (can be used multiple times)",
    )
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return func(*args, **kwargs)

    return wrapper


def async_command(func: Callable) -> Callable:
    """Run an async Click command, closing the container and mapping errors.

    Click's own control-flow exceptions pass through untouched. A declined
    confirmation ends the command quietly with exit code 0. Anything else is
    printed as a styled error and exits with the code its type maps to.
    """

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return asyncio.run(_run_then_close(func, args, kwargs))
        except (click.ClickException, click.Abort, click.exceptions.Exit):
            raise
        except OperationCancelledError:
            return None
        except Exception as e:
            _report_error(args, e)
            sys.exit(exit_code_for(e))

    return wrapper


def create_scan_request(
    targets: list[str],
    timeout: float,
    workers: int,
    use_mdns: bool = False,
    include_failed: bool = False,
) -> ScanRequest:
    if not use_mdns and not targets:
        raise ValueError(NO_TARGETS)

    return ScanRequest(
        targets=targets,
        use_mdns=use_mdns,
        timeout=timeout,
        max_workers=workers,
        include_failed=include_failed,
    )


def error_text(error: Exception) -> str:
    if not isinstance(error, ValidationError):
        return str(error)
    return "; ".join(_validation_issue(issue) for issue in error.errors())


def confirm_action(message: str, default: bool = False) -> bool:
    return click.confirm(message, default=default)


async def _close_container(container: Any) -> None:
    """Close a CLI container's async resources, skipping mock containers.

    The container's HTTP clients (httpx pools) are created inside the running
    event loop, so they must be closed from within it. Guarded on a real async
    ``close`` so unit tests using mock containers are unaffected.
    """
    close = getattr(container, "close", None)
    if inspect.iscoroutinefunction(close):
        try:
            await close()
        except Exception:
            pass


def _container_from_args(args: Any) -> Any:
    if not args:
        return None
    return getattr(getattr(args[0], "obj", None), "container", None)


async def _run_then_close(func: Callable, args: Any, kwargs: Any) -> Any:
    try:
        return await func(*args, **kwargs)
    finally:
        await _close_container(_container_from_args(args))


def _report_error(args: Any, error: Exception) -> None:
    obj = getattr(args[0], "obj", None) if args else None
    console = getattr(obj, "console", None)
    if console is None:
        click.echo(error_text(error), err=True)
        return
    console.print(Messages.error(escape(error_text(error))))
    if getattr(obj, "verbose", False):
        console.print_exception()


def _validation_issue(issue: Any) -> str:
    message = str(issue["msg"]).removeprefix("Value error, ")
    field = ".".join(str(part) for part in issue["loc"])
    return f"{field}: {message}" if field else message

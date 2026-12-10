"""
Tests for common utilities and decorators.
"""

import asyncio

import pytest
from cli.commands.common import (
    async_command,
    create_scan_request,
)
from cli.exceptions import EXIT_VALIDATION, OperationCancelledError


class TestCommonUtilities:

    def test_create_scan_request_with_targets(self):
        scan_request = create_scan_request(
            targets=["192.168.1.0/24"],
            timeout=3.0,
            workers=10,
        )

        assert scan_request.targets == ["192.168.1.0/24"]
        assert scan_request.timeout == 3.0
        assert scan_request.max_workers == 10

    def test_create_scan_request_with_multiple_targets(self):
        scan_request = create_scan_request(
            targets=["192.168.1.100", "192.168.1.101"],
            timeout=5.0,
            workers=20,
        )

        assert scan_request.targets == ["192.168.1.100", "192.168.1.101"]
        assert scan_request.timeout == 5.0
        assert scan_request.max_workers == 20

    def test_create_scan_request_with_mdns(self):
        scan_request = create_scan_request(
            targets=[],
            use_mdns=True,
            timeout=3.0,
            workers=10,
        )

        assert scan_request.use_mdns is True
        assert scan_request.targets == []
        assert scan_request.timeout == 3.0
        assert scan_request.max_workers == 10

    def test_async_command_decorator(self):
        @async_command
        async def test_async_function():
            await asyncio.sleep(0.001)
            return "success"

        result = test_async_function()

        assert result == "success"

    def test_async_command_decorator_with_arguments(self):
        @async_command
        async def test_async_function_with_args(value):
            await asyncio.sleep(0.001)
            return f"result: {value}"

        result = test_async_function_with_args("test")

        assert result == "result: test"

    def test_async_command_decorator_maps_exceptions_to_exit_codes(self):
        @async_command
        async def test_async_function_with_exception():
            await asyncio.sleep(0.001)
            raise ValueError("Test exception")

        with pytest.raises(SystemExit) as excinfo:
            test_async_function_with_exception()

        assert excinfo.value.code == EXIT_VALIDATION

    def test_async_command_decorator_returns_quietly_on_cancel(self):
        @async_command
        async def test_async_function_with_cancel():
            await asyncio.sleep(0.001)
            raise OperationCancelledError("Operation cancelled by user")

        assert test_async_function_with_cancel() is None

    def test_async_command_decorator_escapes_markup_in_error_text(self):
        import io
        from types import SimpleNamespace

        from rich.console import Console

        buffer = io.StringIO()
        ctx = SimpleNamespace(
            obj=SimpleNamespace(
                console=Console(file=buffer, force_terminal=False), verbose=False
            )
        )

        @async_command
        async def test_async_function_with_bracketed_error(ctx):
            await asyncio.sleep(0.001)
            raise ValueError("RPC error at [/rpc/Shelly.GetStatus]: 404")

        with pytest.raises(SystemExit) as excinfo:
            test_async_function_with_bracketed_error(ctx)

        assert excinfo.value.code == EXIT_VALIDATION
        assert "/rpc/Shelly.GetStatus" in buffer.getvalue()

    @pytest.mark.parametrize(
        "fields, message",
        [
            (
                {"targets": []},
                "Either 'targets' must be provided or 'use_mdns' must be True",
            ),
            (
                {"targets": ["192.168.1.1"], "max_workers": 500},
                "max_workers: Input should be less than or equal to 200",
            ),
        ],
    )
    def test_async_command_decorator_prints_request_validation_errors_plainly(
        self, fields, message
    ):
        import io
        from types import SimpleNamespace

        from core.domain.value_objects.scan_request import ScanRequest
        from rich.console import Console

        buffer = io.StringIO()
        ctx = SimpleNamespace(
            obj=SimpleNamespace(
                console=Console(file=buffer, force_terminal=False, width=200),
                verbose=False,
            )
        )

        @async_command
        async def build_request(ctx):
            ScanRequest(**fields)

        with pytest.raises(SystemExit) as excinfo:
            build_request(ctx)

        output = buffer.getvalue()
        assert excinfo.value.code == EXIT_VALIDATION
        assert message in output
        assert "errors.pydantic.dev" not in output
        assert "input_value" not in output

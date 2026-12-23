"""What each device, bulk and export command prints and exits with.

Every test runs the command through ``CliRunner`` with a real Rich console and
mocks only the core use cases that the container hands out.
"""

import csv
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml
from cli.commands.bulk_commands import bulk
from cli.commands.device_commands import device_commands
from cli.commands.export_commands import export_commands
from cli.main import CliContext
from click.testing import CliRunner
from core.domain.entities.config_snapshot import EXPORTABLE_COMPONENT_TYPES
from core.domain.entities.discovered_device import DiscoveredDevice
from core.domain.entities.exceptions import FirmwareConfigurationError
from core.domain.enums.enums import Status
from core.domain.value_objects.action_result import ActionResult
from rich.console import Console

FIRST = "192.168.1.100"
SECOND = "192.168.1.101"
RANGE = "192.168.1.100-101"

REBOOT = ["reboot"]
UPDATE = ["update"]
LOCAL_UPDATE = ["update", "--source", "local"]
TOGGLE = ["toggle", "switch:0"]
EXECUTE = ["actions", "execute", "switch:0", "Toggle"]
ACTION_COMMANDS = [REBOOT, UPDATE, LOCAL_UPDATE, TOGGLE, EXECUTE]
ACTION_IDS = ["reboot", "update", "local-update", "toggle", "execute"]

RAW_PYDANTIC_DUMP = "validation error for"
NO_TARGETS = "No targets specified. Provide device IPs, ranges, or CIDR."
INVALID_TARGET = "targets: Invalid target 'bogus': Invalid IP address 'bogus'"
TOO_MANY_WORKERS = "max_workers: Input should be less than or equal to 200"
TIMEOUT_TOO_LONG = "timeout: Input should be less than or equal to 300"
BRACKETS = "bad [type=value_error] [/b]"


@pytest.fixture
def use_cases():
    return SimpleNamespace(
        scan=AsyncMock(return_value=[]),
        status=AsyncMock(),
        list_actions=AsyncMock(),
        action=AsyncMock(side_effect=_action_succeeds),
        local_update=AsyncMock(side_effect=_local_update_succeeds),
        export_config=AsyncMock(return_value={"devices": {}}),
        apply_config=AsyncMock(return_value=[]),
    )


@pytest.fixture
def context(use_cases):
    container = MagicMock()
    container.close = AsyncMock()
    container.get_scan_interactor.return_value.execute = use_cases.scan
    container.get_status_interactor.return_value.execute = use_cases.status
    container.get_component_actions_interactor.return_value.execute = (
        use_cases.list_actions
    )
    container.get_execute_component_action_interactor.return_value.execute = (
        use_cases.action
    )
    container.get_update_device_from_local_interactor.return_value.execute = (
        use_cases.local_update
    )
    bulk_operations = container.get_bulk_operations_interactor.return_value
    bulk_operations.export_bulk_config = use_cases.export_config
    bulk_operations.apply_bulk_config = use_cases.apply_config

    cli_context = CliContext.__new__(CliContext)
    cli_context.container = container
    cli_context.console = Console(width=200, force_terminal=False, color_system=None)
    cli_context.verbose = False
    return cli_context


@pytest.fixture
def invoke(context, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def _invoke(group, args, answer=None):
        return CliRunner().invoke(group, args, obj=context, input=answer)

    return _invoke


class TestScan:

    def test_prints_the_devices_and_their_count(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST), _device(SECOND)]

        result = invoke(device_commands, ["scan", RANGE])

        assert result.exit_code == 0
        assert FIRST in result.output
        assert SECOND in result.output
        assert "Found 2 devices" in result.output
        request = use_cases.scan.call_args.args[0]
        assert request.targets == [RANGE]
        assert request.include_failed is True
        assert request.timeout == 3.0
        assert request.max_workers == 50

    def test_reports_the_addresses_that_failed(self, invoke, use_cases):
        use_cases.scan.return_value = [
            _device(FIRST),
            _failed(SECOND, Status.ERROR, "boom"),
            _failed("192.168.1.102", Status.UNREACHABLE, "timed out"),
        ]

        result = invoke(device_commands, ["scan", "192.168.1.100-102"])

        assert result.exit_code == 0
        assert (
            "Scanned 3 addresses: 1 devices, 1 did not answer, 1 failed"
            in result.output
        )
        assert f"  {SECOND}  failed: boom" in result.output
        assert "192.168.1.102" not in result.output
        assert (
            "Run again with --show-unreachable to list the 1 addresses that "
            "did not answer." in result.output
        )

    def test_show_unreachable_lists_the_silent_addresses(self, invoke, use_cases):
        use_cases.scan.return_value = [
            _failed(FIRST, Status.UNREACHABLE, "timed out"),
        ]

        result = invoke(device_commands, ["scan", FIRST, "--show-unreachable"])

        assert result.exit_code == 0
        assert f"  {FIRST}  did not answer: timed out" in result.output

    def test_finds_nothing(self, invoke):
        result = invoke(device_commands, ["scan", RANGE])

        assert result.exit_code == 0
        assert "No devices found" in result.output

    def test_scans_by_mdns_without_targets(self, invoke, use_cases):
        result = invoke(device_commands, ["scan", "--use-mdns"])

        assert result.exit_code == 0
        assert use_cases.scan.call_args.args[0].use_mdns is True

    @pytest.mark.parametrize("command", ["scan", "list"])
    def test_refuses_no_targets(self, invoke, use_cases, command):
        result = invoke(device_commands, [command])

        assert result.exit_code == 7
        assert NO_TARGETS in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        use_cases.scan.assert_not_called()

    @pytest.mark.parametrize("command", ["scan", "list"])
    def test_refuses_an_invalid_target(self, invoke, use_cases, command):
        result = invoke(device_commands, [command, "bogus"])

        assert result.exit_code == 7
        assert INVALID_TARGET in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        use_cases.scan.assert_not_called()

    @pytest.mark.parametrize("command", ["scan", "list"])
    @pytest.mark.parametrize(
        ("option", "message"),
        [
            (
                ["--workers", "0"],
                "max_workers: Input should be greater than or equal to 1",
            ),
            (["--workers", "201"], TOO_MANY_WORKERS),
            (
                ["--timeout", "0.05"],
                "timeout: Input should be greater than or equal to 0.1",
            ),
            (["--timeout", "301"], TIMEOUT_TOO_LONG),
        ],
    )
    def test_refuses_limits_out_of_range(
        self, invoke, use_cases, command, option, message
    ):
        result = invoke(device_commands, [command, FIRST, *option])

        assert result.exit_code == 7
        assert message in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        use_cases.scan.assert_not_called()

    def test_passes_the_limits_to_the_scan(self, invoke, use_cases):
        invoke(device_commands, ["scan", FIRST, "--workers", "200", "--timeout", "300"])

        request = use_cases.scan.call_args.args[0]
        assert request.max_workers == 200
        assert request.timeout == 300.0


class TestContainer:

    def test_is_closed_after_a_command(self, invoke, context):
        result = invoke(device_commands, ["scan", FIRST])

        assert result.exit_code == 0
        context.container.close.assert_awaited_once()

    def test_is_closed_after_a_command_that_fails(self, invoke, context):
        result = invoke(device_commands, ["scan"])

        assert result.exit_code == 7
        context.container.close.assert_awaited_once()

    def test_a_failure_to_close_keeps_the_result_of_the_command(self, invoke, context):
        context.container.close.side_effect = RuntimeError("cannot close")

        result = invoke(device_commands, ["scan", FIRST])

        assert result.exit_code == 0
        assert "cannot close" not in result.output


class TestList:

    def test_prints_the_devices(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]

        result = invoke(device_commands, ["list", FIRST])

        assert result.exit_code == 0
        assert FIRST in result.output
        assert "Found 1 devices" in result.output
        assert "Scanned" not in result.output
        assert use_cases.scan.call_args.args[0].include_failed is False

    def test_finds_nothing(self, invoke):
        result = invoke(device_commands, ["list", FIRST])

        assert result.exit_code == 0
        assert "No devices found" in result.output


class TestStatus:

    def test_prints_the_status_of_each_device(
        self, invoke, use_cases, sample_device_status
    ):
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.status.return_value = sample_device_status

        result = invoke(device_commands, ["status", FIRST])

        assert result.exit_code == 0
        assert FIRST in result.output
        assert use_cases.status.call_args.args[0].device_ip == FIRST
        request = use_cases.scan.call_args.args[0]
        assert request.targets == [FIRST]
        assert request.include_failed is False

    def test_reports_a_device_whose_status_read_fails(
        self, invoke, use_cases, sample_device_status
    ):
        use_cases.scan.return_value = [_device(FIRST), _device(SECOND)]
        use_cases.status.side_effect = [sample_device_status, RuntimeError("boom")]

        result = invoke(device_commands, ["status", RANGE])

        assert result.exit_code == 0
        assert f"{SECOND}: boom" in result.output
        assert use_cases.status.await_count == 2

    def test_reports_every_device_when_all_status_reads_fail(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST), _device(SECOND)]
        use_cases.status.side_effect = RuntimeError("boom")

        result = invoke(device_commands, ["status", RANGE])

        assert result.exit_code == 0
        assert f"{FIRST}: boom" in result.output
        assert f"{SECOND}: boom" in result.output

    def test_prints_brackets_in_a_status_error_as_they_are(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.status.side_effect = RuntimeError("bad [type=value_error] [/b]")

        result = invoke(device_commands, ["status", FIRST])

        assert result.exit_code == 0
        assert f"{FIRST}: bad [type=value_error] [/b]" in result.output

    def test_prints_brackets_in_a_verbose_status_error_as_they_are(
        self, invoke, use_cases, context
    ):
        context.verbose = True
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.status.side_effect = RuntimeError(BRACKETS)

        result = invoke(device_commands, ["status", FIRST])

        assert result.exit_code == 0
        assert result.output.count(f"{FIRST}: {BRACKETS}") == 2

    def test_reports_a_device_that_gives_no_status(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.status.return_value = None

        result = invoke(device_commands, ["status", FIRST])

        assert result.exit_code == 0
        assert f"{FIRST}: No response" in result.output

    def test_prints_nothing_when_no_device_answers(self, invoke, use_cases):
        result = invoke(device_commands, ["status", FIRST])

        assert result.exit_code == 0
        assert result.output == ""
        use_cases.status.assert_not_called()

    def test_refuses_no_targets(self, invoke, use_cases):
        result = invoke(device_commands, ["status"])

        assert result.exit_code == 7
        assert NO_TARGETS in result.output
        assert "Examples:" in result.output
        assert "shelly-manager device status 192.168.1.0/24" in result.output
        use_cases.scan.assert_not_called()

    def test_refuses_an_invalid_target(self, invoke, use_cases):
        result = invoke(device_commands, ["status", "bogus"])

        assert result.exit_code == 7
        assert INVALID_TARGET in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        assert "Examples:" in result.output
        use_cases.scan.assert_not_called()

    def test_refuses_workers_out_of_range(self, invoke, use_cases):
        result = invoke(device_commands, ["status", FIRST, "--workers", "201"])

        assert result.exit_code == 7
        assert TOO_MANY_WORKERS in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        assert "Examples:" in result.output
        use_cases.scan.assert_not_called()

    def test_refuses_a_timeout_out_of_range(self, invoke, use_cases):
        result = invoke(device_commands, ["status", FIRST, "--timeout", "301"])

        assert result.exit_code == 7
        assert TIMEOUT_TOO_LONG in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        assert "Examples:" in result.output
        use_cases.scan.assert_not_called()


class TestActionsList:

    def test_prints_the_actions_of_each_device(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.list_actions.return_value = {
            "switch:0": ["Toggle", "Set"],
            "input:0": [],
        }

        result = invoke(device_commands, ["actions", "list", FIRST])

        assert result.exit_code == 0
        assert f"Available Actions - {FIRST}" in result.output
        assert "switch:0: Toggle, Set" in result.output
        assert "input:0: No actions available" in result.output
        assert use_cases.list_actions.call_args.args[0].device_ip == FIRST
        assert use_cases.scan.call_args.args[0].include_failed is False

    def test_filters_by_component_type(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.list_actions.return_value = {
            "switch:0": ["Toggle"],
            "input:0": ["Trigger"],
        }

        result = invoke(
            device_commands, ["actions", "list", FIRST, "--component-type", "switch"]
        )

        assert result.exit_code == 0
        assert "switch:0: Toggle" in result.output
        assert "input:0" not in result.output

    def test_reports_a_device_with_no_actions(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.list_actions.return_value = {}

        result = invoke(device_commands, ["actions", "list", FIRST])

        assert result.exit_code == 0
        assert f"No actions available for {FIRST}" in result.output

    def test_reports_a_device_that_fails(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST), _device(SECOND)]
        use_cases.list_actions.side_effect = [
            {"switch:0": ["Toggle"]},
            RuntimeError("boom"),
        ]

        result = invoke(device_commands, ["actions", "list", RANGE])

        assert result.exit_code == 0
        assert f"Available Actions - {FIRST}" in result.output
        assert f"Failed to get actions for {SECOND}: boom" in result.output

    def test_prints_brackets_in_an_error_as_they_are(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.list_actions.side_effect = RuntimeError(BRACKETS)

        result = invoke(device_commands, ["actions", "list", FIRST])

        assert result.exit_code == 0
        assert f"Failed to get actions for {FIRST}: {BRACKETS}" in result.output

    def test_reports_that_no_device_answered(self, invoke, use_cases):
        result = invoke(device_commands, ["actions", "list", FIRST])

        assert result.exit_code == 0
        assert "No results to display" in result.output
        use_cases.list_actions.assert_not_called()

    def test_refuses_no_targets(self, invoke, use_cases):
        result = invoke(device_commands, ["actions", "list"])

        assert result.exit_code == 7
        assert NO_TARGETS in result.output
        assert "Examples:" in result.output
        assert "shelly-manager device actions list 192.168.1.0/24" in result.output
        use_cases.scan.assert_not_called()

    def test_refuses_an_invalid_target(self, invoke, use_cases):
        result = invoke(device_commands, ["actions", "list", "bogus"])

        assert result.exit_code == 7
        assert INVALID_TARGET in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        assert "Examples:" in result.output
        use_cases.scan.assert_not_called()

    def test_refuses_workers_out_of_range(self, invoke, use_cases):
        result = invoke(device_commands, ["actions", "list", FIRST, "--workers", "201"])

        assert result.exit_code == 7
        assert TOO_MANY_WORKERS in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        use_cases.scan.assert_not_called()

    def test_refuses_a_timeout_out_of_range(self, invoke, use_cases):
        result = invoke(device_commands, ["actions", "list", FIRST, "--timeout", "301"])

        assert result.exit_code == 7
        assert TIMEOUT_TOO_LONG in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        use_cases.scan.assert_not_called()


class TestActionCommands:

    @pytest.mark.parametrize(
        ("command", "title", "calls"),
        [
            (REBOOT, "Component Action Results: shelly.Reboot", "action"),
            (UPDATE, "Component Action Results: shelly.Update", "action"),
            (LOCAL_UPDATE, "Component Action Results: shelly.Update", "local_update"),
            (TOGGLE, "Component Action Results: switch:0.Toggle", "action"),
            (EXECUTE, "Component Action Results: switch:0.Toggle", "action"),
        ],
        ids=ACTION_IDS,
    )
    def test_runs_the_action_on_every_device(
        self, invoke, use_cases, command, title, calls
    ):
        use_cases.scan.return_value = [_device(FIRST), _device(SECOND)]

        result = invoke(device_commands, [*command, RANGE, "--force"])

        assert result.exit_code == 0, result.output
        assert title in result.output
        assert "✓ Success" in result.output
        assert f"done on {FIRST}" in result.output
        assert f"done on {SECOND}" in result.output
        assert "2 successful out of 2 devices" in result.output
        assert "Continue?" not in result.output
        assert getattr(use_cases, calls).await_count == 2
        request = use_cases.scan.call_args.args[0]
        assert request.targets == [RANGE]
        assert request.include_failed is True

    def test_update_names_the_beta_channel_in_the_title(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]

        result = invoke(
            device_commands, ["update", FIRST, "--channel", "beta", "--force"]
        )

        assert result.exit_code == 0
        assert "Component Action Results: shelly.Update (stage=beta)" in result.output
        assert use_cases.action.call_args.args[0].parameters == {"stage": "beta"}

    @pytest.mark.parametrize(
        ("command", "calls", "message"),
        [
            (REBOOT, "action", "Failed to execute Reboot"),
            (UPDATE, "action", "Failed to execute Update"),
            (LOCAL_UPDATE, "local_update", "Failed to update from local store"),
            (TOGGLE, "action", "Failed to execute Toggle"),
            (EXECUTE, "action", "Failed to execute Toggle"),
        ],
        ids=ACTION_IDS,
    )
    def test_fails_when_one_device_raises(
        self, invoke, use_cases, command, calls, message
    ):
        use_cases.scan.return_value = [_device(FIRST), _device(SECOND)]
        getattr(use_cases, calls).side_effect = [
            _result(FIRST, True, "done"),
            RuntimeError("boom"),
        ]

        result = invoke(device_commands, [*command, RANGE, "--force"])

        assert result.exit_code == 1
        assert "✓ Success" in result.output
        assert "✗ Failed" in result.output
        assert message in result.output
        assert "1 successful, 1 failed out of 2 devices" in result.output

    @pytest.mark.parametrize(
        ("command", "calls"),
        [(REBOOT, "action"), (LOCAL_UPDATE, "local_update")],
        ids=["reboot", "local-update"],
    )
    def test_fails_when_one_device_refuses(self, invoke, use_cases, command, calls):
        use_cases.scan.return_value = [_device(FIRST), _device(SECOND)]
        getattr(use_cases, calls).side_effect = [
            _result(FIRST, True, "done"),
            _result(SECOND, False, "refused by the device"),
        ]

        result = invoke(device_commands, [*command, RANGE, "--force"])

        assert result.exit_code == 1
        assert "refused by the device" in result.output
        assert "1 successful, 1 failed out of 2 devices" in result.output

    def test_prints_brackets_in_a_device_message_as_they_are(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.action.side_effect = [_result(FIRST, False, BRACKETS)]

        result = invoke(device_commands, [*REBOOT, FIRST, "--force"])

        assert result.exit_code == 1
        assert BRACKETS in result.output

    def test_prints_brackets_in_the_reason_of_a_silent_address_as_they_are(
        self, invoke, use_cases
    ):
        use_cases.scan.return_value = [_failed(FIRST, Status.UNREACHABLE, BRACKETS)]

        result = invoke(device_commands, [*REBOOT, FIRST, "--force"])

        assert result.exit_code == 1
        assert f"Did not answer: {BRACKETS}" in result.output

    def test_local_update_stops_when_the_firmware_store_is_not_set_up(
        self, invoke, use_cases
    ):
        use_cases.scan.return_value = [_device(FIRST), _device(SECOND)]
        use_cases.local_update.side_effect = FirmwareConfigurationError("no store")

        result = invoke(device_commands, [*LOCAL_UPDATE, RANGE, "--force"])

        assert result.exit_code == 1
        assert "no store" in result.output
        assert "Component Action Results" not in result.output
        assert use_cases.local_update.await_count == 1

    @pytest.mark.parametrize("command", ACTION_COMMANDS, ids=ACTION_IDS)
    def test_fails_for_a_named_address_that_does_not_answer(
        self, invoke, use_cases, command
    ):
        use_cases.scan.return_value = [
            _device(FIRST),
            _failed(SECOND, Status.UNREACHABLE, "timed out"),
        ]

        result = invoke(device_commands, [*command, FIRST, SECOND, "--force"])

        assert result.exit_code == 1
        assert "Did not answer: timed out" in result.output
        assert "1 successful, 1 failed out of 2 devices" in result.output

    @pytest.mark.parametrize("command", ACTION_COMMANDS, ids=ACTION_IDS)
    def test_skips_the_silent_addresses_of_a_range(self, invoke, use_cases, command):
        use_cases.scan.return_value = [
            _device(FIRST),
            _failed(SECOND, Status.UNREACHABLE, "timed out"),
        ]

        result = invoke(device_commands, [*command, RANGE, "--force"])

        assert result.exit_code == 0
        assert SECOND not in result.output
        assert "1 successful out of 1 devices" in result.output

    @pytest.mark.parametrize("command", ACTION_COMMANDS, ids=ACTION_IDS)
    def test_reports_a_range_address_that_answered_with_an_error(
        self, invoke, use_cases, command
    ):
        use_cases.scan.return_value = [
            _device(FIRST),
            _failed(SECOND, Status.ERROR, "bad frame"),
        ]

        result = invoke(device_commands, [*command, RANGE, "--force"])

        assert result.exit_code == 1
        assert "Failed: bad frame" in result.output

    @pytest.mark.parametrize("command", ACTION_COMMANDS, ids=ACTION_IDS)
    def test_fails_when_no_device_answers_in_a_range(self, invoke, use_cases, command):
        use_cases.scan.return_value = [
            _failed(FIRST, Status.UNREACHABLE, "timed out"),
            _failed(SECOND, Status.UNREACHABLE, "timed out"),
        ]

        result = invoke(device_commands, [*command, RANGE])

        assert result.exit_code == 1
        assert "No device answered at the given targets" in result.output
        assert "Continue?" not in result.output

    @pytest.mark.parametrize(
        ("command", "description", "calls"),
        [
            (REBOOT, "About to execute: Reboot on shelly", "action"),
            (UPDATE, "About to execute: Update on shelly", "action"),
            (
                LOCAL_UPDATE,
                "About to execute: Update from local store",
                "local_update",
            ),
            (TOGGLE, "About to execute: Toggle on switch:0", "action"),
            (EXECUTE, "About to execute: Toggle on switch:0", "action"),
        ],
        ids=ACTION_IDS,
    )
    def test_does_nothing_when_the_confirmation_is_declined(
        self, invoke, use_cases, command, description, calls
    ):
        use_cases.scan.return_value = [_device(FIRST)]

        result = invoke(device_commands, [*command, FIRST], answer="n\n")

        assert result.exit_code == 0
        assert description in result.output
        assert f"Target devices: {FIRST}" in result.output
        assert "Continue? [y/N]:" in result.output
        assert "Component Action Results" not in result.output
        getattr(use_cases, calls).assert_not_called()

    @pytest.mark.parametrize(
        ("command", "calls"),
        [(REBOOT, "action"), (LOCAL_UPDATE, "local_update")],
        ids=["reboot", "local-update"],
    )
    def test_runs_when_the_confirmation_is_accepted(
        self, invoke, use_cases, command, calls
    ):
        use_cases.scan.return_value = [_device(FIRST)]

        result = invoke(device_commands, [*command, FIRST], answer="y\n")

        assert result.exit_code == 0
        assert "1 successful out of 1 devices" in result.output
        assert getattr(use_cases, calls).await_count == 1

    def test_the_confirmation_names_three_devices_and_counts_the_rest(
        self, invoke, use_cases
    ):
        use_cases.scan.return_value = [
            _device(f"192.168.1.{last}") for last in range(100, 105)
        ]

        result = invoke(device_commands, ["reboot", "192.168.1.100-104"], answer="n\n")

        assert (
            "Target devices: 192.168.1.100, 192.168.1.101, 192.168.1.102 and 2 more"
            in result.output
        )

    @pytest.mark.parametrize(
        ("command", "example"),
        [
            (REBOOT, "shelly-manager device reboot 192.168.1.0/24 --force"),
            (UPDATE, "shelly-manager device update 192.168.1.0/24 --channel beta"),
            (
                LOCAL_UPDATE,
                "shelly-manager device update 192.168.1.0/24 --channel beta",
            ),
            (TOGGLE, "shelly-manager device toggle switch:1 192.168.1.0/24"),
            (
                EXECUTE,
                "shelly-manager device actions execute switch:0 Toggle "
                "-t 192.168.1.0/24",
            ),
        ],
        ids=ACTION_IDS,
    )
    def test_refuses_no_targets(self, invoke, use_cases, command, example):
        result = invoke(device_commands, [*command, "--force"])

        assert result.exit_code == 7
        assert NO_TARGETS in result.output
        assert "Examples:" in result.output
        assert example in result.output
        use_cases.scan.assert_not_called()

    @pytest.mark.parametrize("command", ACTION_COMMANDS, ids=ACTION_IDS)
    def test_refuses_an_invalid_target(self, invoke, use_cases, command):
        result = invoke(device_commands, [*command, "bogus", "--force"])

        assert result.exit_code == 7
        assert INVALID_TARGET in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        assert "Examples:" in result.output
        use_cases.scan.assert_not_called()

    @pytest.mark.parametrize("command", ACTION_COMMANDS, ids=ACTION_IDS)
    def test_refuses_workers_out_of_range(self, invoke, use_cases, command):
        result = invoke(
            device_commands, [*command, FIRST, "--force", "--workers", "201"]
        )

        assert result.exit_code == 7
        assert TOO_MANY_WORKERS in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        assert "Examples:" in result.output
        use_cases.scan.assert_not_called()

    @pytest.mark.parametrize("command", ACTION_COMMANDS, ids=ACTION_IDS)
    def test_refuses_a_timeout_out_of_range(self, invoke, use_cases, command):
        result = invoke(
            device_commands, [*command, FIRST, "--force", "--timeout", "301"]
        )

        assert result.exit_code == 7
        assert TIMEOUT_TOO_LONG in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        assert "Examples:" in result.output
        use_cases.scan.assert_not_called()

    def test_reports_the_missing_targets_before_the_limit(self, invoke):
        result = invoke(device_commands, ["reboot", "--force", "--workers", "201"])

        assert result.exit_code == 7
        assert NO_TARGETS in result.output
        assert "max_workers" not in result.output

    @pytest.mark.parametrize("command", ACTION_COMMANDS, ids=ACTION_IDS)
    def test_accepts_as_many_workers_as_a_scan(self, invoke, use_cases, command):
        use_cases.scan.return_value = [_device(FIRST)]

        result = invoke(
            device_commands, [*command, FIRST, "--force", "--workers", "200"]
        )

        assert result.exit_code == 0
        assert use_cases.scan.call_args.args[0].max_workers == 200


class TestBulkReboot:

    def test_is_the_device_reboot_command(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]

        result = invoke(bulk, ["reboot", FIRST, "--force"])

        assert result.exit_code == 0
        assert "Component Action Results: shelly.Reboot" in result.output
        assert "1 successful out of 1 devices" in result.output

    def test_refuses_no_targets(self, invoke):
        result = invoke(bulk, ["reboot", "--force"])

        assert result.exit_code == 7
        assert "No targets specified" in result.output


class TestBulkConfigExport:

    ARGS = ["config", "export", "--components", "switch,input", "-o", "out.json"]

    def test_writes_the_exported_configuration(self, invoke, use_cases, tmp_path):
        use_cases.scan.return_value = [_device(FIRST), _device(SECOND)]
        exported = {"devices": {FIRST: {"components": {"switch:0": {}}}}}
        use_cases.export_config.return_value = exported

        result = invoke(bulk, [*self.ARGS, RANGE])

        assert result.exit_code == 0
        assert "Configuration exported to out.json" in result.output
        assert json.loads((tmp_path / "out.json").read_text()) == exported
        use_cases.export_config.assert_awaited_once_with(
            [FIRST, SECOND], ["switch", "input"]
        )
        request = use_cases.scan.call_args.args[0]
        assert request.targets == [RANGE]
        assert request.max_workers == 10
        assert request.timeout == 3.0
        assert request.include_failed is False

    def test_prints_brackets_in_a_write_error_as_they_are(
        self, invoke, use_cases, tmp_path
    ):
        use_cases.scan.return_value = [_device(FIRST)]
        (tmp_path / "[b]").mkdir()

        result = invoke(
            bulk,
            [
                "config",
                "export",
                FIRST,
                "--components",
                "switch",
                "-o",
                "[b]",
                "--force",
            ],
        )

        assert result.exit_code == 1
        assert "Is a directory: '[b]'" in result.output

    def test_refuses_to_overwrite_without_force(self, invoke, use_cases, tmp_path):
        (tmp_path / "out.json").write_text("old")

        result = invoke(bulk, [*self.ARGS, FIRST])

        assert result.exit_code == 1
        assert (
            "Error: Output file 'out.json' already exists. Use --force to overwrite."
            in result.output
        )
        assert (tmp_path / "out.json").read_text() == "old"
        use_cases.scan.assert_not_called()

    def test_overwrites_with_force(self, invoke, use_cases, tmp_path):
        (tmp_path / "out.json").write_text("old")
        use_cases.scan.return_value = [_device(FIRST)]

        result = invoke(bulk, [*self.ARGS, FIRST, "--force"])

        assert result.exit_code == 0
        assert json.loads((tmp_path / "out.json").read_text()) == {"devices": {}}

    def test_refuses_no_targets(self, invoke, use_cases, tmp_path):
        result = invoke(bulk, self.ARGS)

        assert result.exit_code == 7
        assert NO_TARGETS in result.output
        assert not (tmp_path / "out.json").exists()
        use_cases.scan.assert_not_called()

    def test_fails_when_no_device_answers(self, invoke, use_cases):
        result = invoke(bulk, [*self.ARGS, FIRST])

        assert result.exit_code == 7
        assert "No devices found or specified" in result.output
        use_cases.export_config.assert_not_called()

    def test_refuses_an_invalid_target(self, invoke, use_cases):
        result = invoke(bulk, [*self.ARGS, "bogus"])

        assert result.exit_code == 7
        assert INVALID_TARGET in result.output
        assert RAW_PYDANTIC_DUMP not in result.output
        use_cases.scan.assert_not_called()

    def test_refuses_workers_out_of_range(self, invoke, use_cases):
        result = invoke(bulk, [*self.ARGS, FIRST, "--workers", "201"])

        assert result.exit_code == 7
        assert TOO_MANY_WORKERS in result.output
        use_cases.scan.assert_not_called()


class TestBulkConfigApply:

    ARGS = ["config", "apply", "--component", "switch", "--config", '{"a": 1}']

    def test_applies_the_configuration_to_every_device(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST), _device(SECOND)]
        use_cases.apply_config.return_value = [
            _result(FIRST, True, "applied"),
            _result(SECOND, False, "refused", error="boom"),
        ]

        result = invoke(bulk, [*self.ARGS, RANGE, "--force"])

        assert result.exit_code == 0
        assert "Configuration applied successfully to 1 components" in result.output
        assert "1 components failed" in result.output
        assert f"  {SECOND}: boom" in result.output
        assert "Do you want to continue?" not in result.output
        use_cases.apply_config.assert_awaited_once_with(
            [FIRST, SECOND], "switch", {"a": 1}
        )
        assert use_cases.scan.call_args.args[0].max_workers == 10

    def test_prints_brackets_in_a_device_error_as_they_are(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.apply_config.return_value = [
            _result(FIRST, False, "refused", error=BRACKETS)
        ]

        result = invoke(bulk, [*self.ARGS, FIRST, "--force"])

        assert result.exit_code == 0
        assert f"  {FIRST}: {BRACKETS}" in result.output

    def test_reads_the_configuration_from_a_file(self, invoke, use_cases, tmp_path):
        (tmp_path / "switch.json").write_text('{"b": 2}')
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.apply_config.return_value = [_result(FIRST, True, "applied")]

        result = invoke(
            bulk,
            [
                "config",
                "apply",
                FIRST,
                "--component",
                "switch",
                "--config-file",
                "switch.json",
                "--force",
            ],
        )

        assert result.exit_code == 0
        assert "Configuration applied successfully to 1 components" in result.output
        assert "components failed" not in result.output
        use_cases.apply_config.assert_awaited_once_with([FIRST], "switch", {"b": 2})

    def test_does_nothing_when_the_confirmation_is_declined(self, invoke, use_cases):
        result = invoke(bulk, [*self.ARGS, FIRST], answer="n\n")

        assert result.exit_code == 1
        assert (
            "You are about to apply configuration to switch components on 1 devices."
            in result.output
        )
        assert "Configuration source: command line" in result.output
        assert "Do you want to continue? [y/N]:" in result.output
        assert "Operation cancelled." in result.output
        use_cases.scan.assert_not_called()
        use_cases.apply_config.assert_not_called()

    def test_applies_when_the_confirmation_is_accepted(self, invoke, use_cases):
        use_cases.scan.return_value = [_device(FIRST)]
        use_cases.apply_config.return_value = [_result(FIRST, True, "applied")]

        result = invoke(bulk, [*self.ARGS, FIRST], answer="y\n")

        assert result.exit_code == 0
        assert "Configuration applied successfully to 1 components" in result.output

    @pytest.mark.parametrize("config", ["[1]", "null", '"text"'])
    def test_refuses_a_configuration_that_is_not_an_object(
        self, invoke, use_cases, config
    ):
        result = invoke(
            bulk,
            ["config", "apply", FIRST, "--component", "switch", "--config", config],
        )

        assert result.exit_code == 7
        assert "Configuration must be a JSON object" in result.output
        assert "Do you want to continue?" not in result.output
        use_cases.scan.assert_not_called()
        use_cases.apply_config.assert_not_called()

    def test_refuses_a_configuration_file_that_is_not_an_object(
        self, invoke, use_cases, tmp_path
    ):
        (tmp_path / "switch.json").write_text("[1]")

        result = invoke(
            bulk,
            [
                "config",
                "apply",
                FIRST,
                "--component",
                "switch",
                "--config-file",
                "switch.json",
                "--force",
            ],
        )

        assert result.exit_code == 7
        assert "Configuration must be a JSON object" in result.output
        use_cases.apply_config.assert_not_called()

    def test_refuses_no_targets(self, invoke, use_cases):
        result = invoke(bulk, [*self.ARGS, "--force"])

        assert result.exit_code == 7
        assert NO_TARGETS in result.output
        use_cases.scan.assert_not_called()

    def test_fails_when_no_device_answers(self, invoke, use_cases):
        result = invoke(bulk, [*self.ARGS, FIRST, "--force"])

        assert result.exit_code == 7
        assert "No devices found or specified" in result.output
        use_cases.apply_config.assert_not_called()

    def test_refuses_an_invalid_target(self, invoke, use_cases):
        result = invoke(bulk, [*self.ARGS, "bogus", "--force"])

        assert result.exit_code == 7
        assert INVALID_TARGET in result.output
        assert RAW_PYDANTIC_DUMP not in result.output

    def test_refuses_workers_out_of_range(self, invoke, use_cases):
        result = invoke(bulk, [*self.ARGS, FIRST, "--force", "--workers", "201"])

        assert result.exit_code == 7
        assert TOO_MANY_WORKERS in result.output
        use_cases.scan.assert_not_called()


class TestExportDevices:

    def test_writes_json_by_default(
        self, invoke, use_cases, sample_device_status, tmp_path
    ):
        use_cases.status.return_value = sample_device_status

        result = invoke(export_commands, ["devices", FIRST])

        assert result.exit_code == 0
        assert "Getting status from 1 devices..." in result.output
        assert "Exporting 1 devices to devices.json..." in result.output
        assert "Exported 1 devices to devices.json" in result.output
        assert "Export Summary" in result.output
        exported = json.loads((tmp_path / "devices.json").read_text())
        assert exported["metadata"]["total_devices"] == 1
        assert exported["metadata"]["format"] == "json"
        assert exported["metadata"]["include_config"] is False
        assert exported["metadata"]["scan_settings"] == {
            "targets": [FIRST],
            "timeout": 5.0,
        }
        assert [device["ip"] for device in exported["devices"]] == [FIRST]
        assert exported["devices"][0]["device_name"] == "Test Device"
        assert "configuration" not in exported["devices"][0]
        use_cases.scan.assert_not_called()

    def test_writes_pretty_json(
        self, invoke, use_cases, sample_device_status, tmp_path
    ):
        use_cases.status.return_value = sample_device_status

        result = invoke(export_commands, ["devices", FIRST, "--pretty"])

        assert result.exit_code == 0
        assert (tmp_path / "devices.json").read_text().startswith('{\n  "metadata"')

    def test_writes_yaml(self, invoke, use_cases, sample_device_status, tmp_path):
        use_cases.status.return_value = sample_device_status

        result = invoke(export_commands, ["devices", FIRST, "--format", "yaml"])

        assert result.exit_code == 0
        exported = yaml.safe_load((tmp_path / "devices.yaml").read_text())
        assert [device["ip"] for device in exported["devices"]] == [FIRST]

    def test_writes_csv(self, invoke, use_cases, sample_device_status, tmp_path):
        use_cases.status.return_value = sample_device_status

        result = invoke(
            export_commands, ["devices", FIRST, "--format", "csv", "-o", "out.csv"]
        )

        assert result.exit_code == 0
        with open(tmp_path / "out.csv", newline="") as exported:
            rows = list(csv.DictReader(exported))
        assert [row["ip"] for row in rows] == [FIRST]
        assert rows[0]["device_name"] == "Test Device"
        assert rows[0]["switch_count"] == "0"

    def test_includes_the_configuration(
        self, invoke, use_cases, sample_device_status, tmp_path
    ):
        use_cases.status.return_value = sample_device_status
        use_cases.export_config.return_value = {
            "devices": {FIRST: {"components": {"switch:0": {"name": "lamp"}}}}
        }

        result = invoke(export_commands, ["devices", FIRST, "--include-config"])

        assert result.exit_code == 0
        assert f"Config for {FIRST}" in result.output
        exported = json.loads((tmp_path / "devices.json").read_text())
        assert exported["devices"][0]["configuration"] == {"switch:0": {"name": "lamp"}}
        use_cases.export_config.assert_awaited_once_with(
            [FIRST], sorted(EXPORTABLE_COMPONENT_TYPES)
        )

    def test_exports_the_devices_that_answer_and_reports_the_rest(
        self, invoke, use_cases, sample_device_status, tmp_path
    ):
        use_cases.status.side_effect = [sample_device_status, RuntimeError("boom")]

        result = invoke(export_commands, ["devices", RANGE])

        assert result.exit_code == 0
        assert f"✅ {FIRST}" in result.output
        assert f"❌ {SECOND}: boom" in result.output
        exported = json.loads((tmp_path / "devices.json").read_text())
        assert exported["metadata"]["total_devices"] == 1

    def test_prints_brackets_in_a_status_error_as_they_are(self, invoke, use_cases):
        use_cases.status.side_effect = RuntimeError(BRACKETS)

        result = invoke(export_commands, ["devices", FIRST])

        assert f"❌ {FIRST}: {BRACKETS}" in result.output

    def test_prints_brackets_in_a_configuration_error_as_they_are(
        self, invoke, use_cases, sample_device_status
    ):
        use_cases.status.return_value = sample_device_status
        use_cases.export_config.side_effect = RuntimeError(BRACKETS)

        result = invoke(export_commands, ["devices", FIRST, "--include-config"])

        assert result.exit_code == 0
        assert f"Error getting configurations: {BRACKETS}" in result.output

    def test_prints_brackets_in_a_write_error_as_they_are(
        self, invoke, use_cases, sample_device_status, tmp_path
    ):
        use_cases.status.return_value = sample_device_status
        (tmp_path / "[b]").mkdir()

        result = invoke(export_commands, ["devices", FIRST, "-o", "[b]", "--force"])

        assert result.exit_code == 1
        assert "Error during export: [Errno 21] Is a directory: '[b]'" in result.output

    def test_prints_an_opening_tag_in_the_output_path_as_it_is(
        self, invoke, use_cases, sample_device_status, tmp_path
    ):
        use_cases.status.return_value = sample_device_status

        result = invoke(export_commands, ["devices", FIRST, "-o", "out[bold].json"])

        assert result.exit_code == 0
        assert result.output.count("out[bold].json") == 3
        assert (tmp_path / "out[bold].json").exists()

    def test_prints_a_closing_tag_in_the_output_path_as_it_is(
        self, invoke, use_cases, sample_device_status, tmp_path
    ):
        use_cases.status.return_value = sample_device_status
        (tmp_path / "out[").mkdir()

        result = invoke(export_commands, ["devices", FIRST, "-o", "out[/x].json"])

        assert result.exit_code == 0
        assert result.output.count("out[/x].json") == 3
        assert "Error during export" not in result.output
        assert (tmp_path / "out[" / "x].json").exists()

    def test_aborts_when_no_device_answers(self, invoke, use_cases, tmp_path):
        use_cases.status.side_effect = RuntimeError("boom")

        result = invoke(export_commands, ["devices", FIRST])

        assert result.exit_code == 1
        assert "No devices responded" in result.output
        assert "Aborted!" in result.output
        assert not (tmp_path / "devices.json").exists()

    def test_refuses_no_targets(self, invoke, use_cases):
        result = invoke(export_commands, ["devices"])

        assert result.exit_code == 7
        assert NO_TARGETS in result.output
        use_cases.status.assert_not_called()

    def test_aborts_on_an_invalid_target(self, invoke, use_cases):
        result = invoke(export_commands, ["devices", "bogus"])

        assert result.exit_code == 1
        assert "Error parsing targets: Invalid IP address 'bogus'" in result.output
        assert "Aborted!" in result.output
        use_cases.status.assert_not_called()

    def test_keeps_the_file_when_the_overwrite_is_declined(
        self, invoke, use_cases, tmp_path
    ):
        (tmp_path / "devices.json").write_text("old")

        result = invoke(export_commands, ["devices", FIRST], answer="n\n")

        assert result.exit_code == 0
        assert "File devices.json already exists. Overwrite? [y/N]:" in result.output
        assert "Export cancelled" in result.output
        assert (tmp_path / "devices.json").read_text() == "old"
        use_cases.status.assert_not_called()

    @pytest.mark.parametrize(
        ("extra", "answer"), [([], "y\n"), (["--force"], None)], ids=["yes", "force"]
    )
    def test_overwrites_the_file(
        self, invoke, use_cases, sample_device_status, tmp_path, extra, answer
    ):
        (tmp_path / "devices.json").write_text("old")
        use_cases.status.return_value = sample_device_status

        result = invoke(export_commands, ["devices", FIRST, *extra], answer=answer)

        assert result.exit_code == 0
        exported = json.loads((tmp_path / "devices.json").read_text())
        assert exported["metadata"]["total_devices"] == 1


def _device(ip):
    return DiscoveredDevice(
        ip=ip,
        status=Status.DETECTED,
        device_id=f"shelly-{ip}",
        device_type="SHPM-1",
        device_name=f"Device {ip}",
        firmware_version="1.0.0",
        response_time=0.1,
    )


def _failed(ip, status, error):
    return DiscoveredDevice(ip=ip, status=status, error_message=error)


def _result(ip, success, message, error=None):
    return ActionResult(
        success=success,
        action_type="test",
        device_ip=ip,
        message=message,
        error=error,
    )


def _action_succeeds(request):
    return _result(request.device_ip, True, f"done on {request.device_ip}")


def _local_update_succeeds(request, channel):
    return _result(request.device_ip, True, f"done on {request.device_ip}")

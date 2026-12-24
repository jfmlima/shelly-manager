"""
Tests for target parsing utilities.
"""

import re
from unittest.mock import Mock

import pytest
from core.utils import target_parser
from core.utils.target_parser import (
    MAX_TARGET_ADDRESSES,
    count_targets,
    expand_targets,
    parse_target,
    validate_target,
    validate_targets,
)


def test_it_parses_single_ip():
    result = list(parse_target("192.168.1.1"))
    assert result == ["192.168.1.1"]


def test_it_parses_ip_range_full():
    result = list(parse_target("192.168.1.1-192.168.1.3"))
    assert result == ["192.168.1.1", "192.168.1.2", "192.168.1.3"]


def test_it_parses_ip_range_short():
    result = list(parse_target("192.168.1.1-3"))
    assert result == ["192.168.1.1", "192.168.1.2", "192.168.1.3"]


def test_it_parses_cidr():
    # /30 has 2 hosts
    result = list(parse_target("192.168.1.0/30"))
    assert result == ["192.168.1.1", "192.168.1.2"]


def test_it_parses_cidr_32():
    result = list(parse_target("192.168.1.1/32"))
    assert result == ["192.168.1.1"]


def test_it_expands_targets():
    targets = ["192.168.1.1", "192.168.1.10-12"]
    result = expand_targets(targets)
    assert result == ["192.168.1.1", "192.168.1.10", "192.168.1.11", "192.168.1.12"]


def test_it_expands_overlapping_targets_to_each_ip_once():
    targets = ["192.168.1.2", "192.168.1.0/30", "192.168.1.2"]
    result = expand_targets(targets)
    assert result == ["192.168.1.2", "192.168.1.1"]


def test_it_validates_target_valid():
    validate_target("192.168.1.1")
    validate_target("192.168.1.1-50")
    validate_target("192.168.1.0/24")


def test_it_validates_target_invalid():
    with pytest.raises(ValueError):
        validate_target("invalid")
    with pytest.raises(ValueError):
        validate_target("192.168.1.256")
    with pytest.raises(ValueError):
        validate_target("192.168.1.0/33")


@pytest.mark.parametrize(
    ("target", "first", "last", "count"),
    [
        ("192.168.1.1", "192.168.1.1", "192.168.1.1", 1),
        (" 192.168.1.1 ", "192.168.1.1", "192.168.1.1", 1),
        ("192.168.1.1-192.168.2.1", "192.168.1.1", "192.168.2.1", 257),
        ("192.168.1.1-3", "192.168.1.1", "192.168.1.3", 3),
        ("192.168.1.1 - 5", "192.168.1.1", "192.168.1.5", 5),
        ("192.168.1.5/24", "192.168.1.1", "192.168.1.254", 254),
        ("192.168.1.0/30", "192.168.1.1", "192.168.1.2", 2),
        ("192.168.1.0/31", "192.168.1.0", "192.168.1.1", 2),
        ("192.168.1.1/32", "192.168.1.1", "192.168.1.1", 1),
        ("1.2.3.4/255.255.255.0", "1.2.3.1", "1.2.3.254", 254),
    ],
)
def test_it_covers_the_same_addresses_in_the_parse_and_the_count(
    target, first, last, count
):
    addresses = list(parse_target(target))

    assert (addresses[0], addresses[-1]) == (first, last)
    assert len(addresses) == count
    assert count_targets([target]) == count


@pytest.mark.parametrize(
    ("target", "message"),
    [
        ("", "Empty target string"),
        ("invalid", "Invalid IP address 'invalid'"),
        ("192.168.001.001", "Invalid IP address"),
        ("192.168.1.1,192.168.1.2", "Invalid IP address"),
        ("192.168.1.0/24abc", "Invalid CIDR notation '192.168.1.0/24abc'"),
        ("192.168.1.0/ 24", "Invalid CIDR notation"),
        ("192.168.1.0/+24", "Invalid CIDR notation"),
        ("192.168.1.1/24/3", "Invalid CIDR notation"),
        ("::1/128", "Invalid CIDR notation '::1/128'"),
        ("192.168.1.1-", "Invalid IP range '192.168.1.1-'"),
        ("192.168.1.1-192.168.1.5-9", "Invalid IP range"),
        ("192.168.1.10-5", "Invalid IP range"),
        ("192.168.1.1-300", "Invalid IP range"),
        ("192.168.1.1-2.5", "Invalid IP range"),
        ("192.168.1.1-01", "Invalid IP range"),
        ("192.168.1.1-+5", "Invalid IP range"),
    ],
)
def test_it_refuses_an_invalid_target(target, message):
    with pytest.raises(ValueError, match=re.escape(message)):
        validate_target(target)
    with pytest.raises(ValueError, match=re.escape(message)):
        list(parse_target(target))


def test_it_counts_an_address_once_for_each_target_that_covers_it():
    assert count_targets(["192.168.1.1", "192.168.1.0/30"]) == 3


@pytest.mark.parametrize(
    "targets",
    [
        ["10.0.0.0-10.0.255.255"],
        ["10.0.0.0/16", "192.168.1.1-2"],
    ],
)
def test_it_accepts_targets_at_the_limit(targets):
    assert count_targets(targets) == MAX_TARGET_ADDRESSES
    validate_targets(targets)
    assert len(expand_targets(targets)) == MAX_TARGET_ADDRESSES


@pytest.mark.parametrize(
    ("targets", "count"),
    [
        (["10.0.0.0-10.1.0.0"], "65,537"),
        (["10.0.0.0/16", "192.168.1.1-3"], "65,537"),
        (["10.0.0.0/12"], "1,048,574"),
        (["0.0.0.0/0"], "4,294,967,294"),
    ],
)
def test_it_refuses_targets_over_the_limit_without_expanding_them(
    targets, count, monkeypatch
):
    monkeypatch.setattr(target_parser, "parse_target", _fail_on_expansion)
    message = f"^Targets cover {count} addresses; the limit is 65,536$"

    with pytest.raises(ValueError, match=message):
        validate_targets(targets)
    with pytest.raises(ValueError, match=message):
        expand_targets(targets)


def test_it_validates_a_large_target_without_expanding_it(monkeypatch):
    monkeypatch.setattr(target_parser, "parse_target", _fail_on_expansion)

    validate_target("10.0.0.0/8")


def test_it_names_the_invalid_target_in_a_list():
    with pytest.raises(
        ValueError, match="^Invalid target 'bogus': Invalid IP address 'bogus'"
    ):
        validate_targets(["192.168.1.1", "bogus"])


def test_it_names_the_invalid_target_when_the_others_are_over_the_limit():
    with pytest.raises(ValueError, match="^Invalid target 'bogus'"):
        validate_targets(["10.0.0.0/8", "bogus"])


def test_it_parses_each_target_once_when_it_validates_a_list(monkeypatch):
    bounds = Mock(wraps=target_parser._target_bounds)
    monkeypatch.setattr(target_parser, "_target_bounds", bounds)

    validate_targets(["192.168.1.1", "192.168.1.0/24", "192.168.2.1-9"])

    assert bounds.call_count == 3


def _fail_on_expansion(target):
    raise AssertionError(f"{target} was expanded")

"""
Target parsing utilities for IP addresses, ranges, and CIDR notation.
"""

import ipaddress
from collections.abc import Iterator

MAX_TARGET_ADDRESSES = 65_536


def parse_target(target: str) -> Iterator[str]:
    """
    Parse a target string and yield individual IPs.

    Supports:
    - Single IP: "192.168.1.1"
    - IP range: "192.168.1.1-192.168.1.254" or "192.168.1.1-254"
    - CIDR notation: "192.168.1.0/24"

    Args:
        target: Target string to parse

    Yields:
        Individual IP addresses

    Raises:
        ValueError: If target format is invalid
    """
    first, last = _target_bounds(target)
    for address in range(first, last + 1):
        yield str(ipaddress.IPv4Address(address))


def expand_targets(targets: list[str]) -> list[str]:
    """
    Expand all targets into individual IP addresses.

    Args:
        targets: List of target strings (IPs, ranges, CIDR)

    Returns:
        Each IP address once, in the order it first appears

    Raises:
        ValueError: If any target format is invalid, or the targets cover more
            than MAX_TARGET_ADDRESSES addresses
    """
    _require_within_limit(count_targets(targets))
    result: dict[str, None] = {}
    for target in targets:
        result.update(dict.fromkeys(parse_target(target)))
    return list(result)


def validate_target(target: str) -> None:
    """
    Validate a target string without expanding it.

    Args:
        target: Target string to validate

    Raises:
        ValueError: If target format is invalid
    """
    _target_bounds(target)


def validate_targets(targets: list[str]) -> None:
    """
    Validate each target string and the number of addresses they cover together.

    Args:
        targets: List of target strings (IPs, ranges, CIDR)

    Raises:
        ValueError: If any target format is invalid, or the targets cover more
            than MAX_TARGET_ADDRESSES addresses
    """
    count = 0
    for target in targets:
        try:
            count += count_targets([target])
        except ValueError as e:
            raise ValueError(f"Invalid target '{target}': {e}") from e
    _require_within_limit(count)


def count_targets(targets: list[str]) -> int:
    """
    Count the addresses that the targets cover, without expanding them.

    An address that more than one target covers counts each time.

    Args:
        targets: List of target strings (IPs, ranges, CIDR)

    Returns:
        The number of addresses

    Raises:
        ValueError: If any target format is invalid
    """
    total = 0
    for target in targets:
        first, last = _target_bounds(target)
        total += last - first + 1
    return total


def _require_within_limit(count: int) -> None:
    if count > MAX_TARGET_ADDRESSES:
        raise ValueError(
            f"Targets cover {count:,} addresses; "
            f"the limit is {MAX_TARGET_ADDRESSES:,}"
        )


def _target_bounds(target: str) -> tuple[int, int]:
    """Return the first and the last address of a target as integers."""
    target = target.strip()

    if not target:
        raise ValueError("Empty target string")

    # CIDR notation
    if "/" in target:
        try:
            network = ipaddress.IPv4Network(target, strict=False)
        except ValueError as e:
            raise ValueError(f"Invalid CIDR notation '{target}': {e}") from e
        first = int(network.network_address)
        last = int(network.broadcast_address)
        # For /31 and /32, include all addresses
        if network.num_addresses <= 2:
            return first, last
        # Exclude network and broadcast for larger subnets
        return first + 1, last - 1

    # IP range
    if "-" in target:
        parts = target.split("-", 1)
        start_str = parts[0].strip()
        end_str = parts[1].strip()

        try:
            start_ip = ipaddress.IPv4Address(start_str)

            # Handle short form: "192.168.1.1-254" → "192.168.1.1-192.168.1.254"
            if "." not in end_str:
                # end_str is just the last octet
                start_parts = start_str.split(".")
                end_str = ".".join(start_parts[:3]) + "." + end_str

            end_ip = ipaddress.IPv4Address(end_str)

            if start_ip > end_ip:
                raise ValueError(f"Start IP {start_ip} is greater than end IP {end_ip}")
        except ValueError as e:
            raise ValueError(f"Invalid IP range '{target}': {e}") from e
        return int(start_ip), int(end_ip)

    # Single IP
    try:
        address = int(ipaddress.IPv4Address(target))
    except ValueError as e:
        raise ValueError(f"Invalid IP address '{target}': {e}") from e
    return address, address


__all__ = [
    "MAX_TARGET_ADDRESSES",
    "count_targets",
    "expand_targets",
    "parse_target",
    "validate_target",
    "validate_targets",
]

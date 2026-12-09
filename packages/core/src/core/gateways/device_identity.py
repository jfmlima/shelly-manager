from collections import Counter
from time import time
from typing import Any

from ..domain.credentials import Credential
from ..services.authentication_service import AuthenticationService
from ..utils.validation import is_valid_mac, normalize_mac

PROTECTED_TTL_SECONDS = 3600
GLOBAL_CREDENTIAL = "*"


class DeviceIdentity:
    """Which device is at an address, and the credential to send it.

    Both transports read credentials from one instance, so a changed
    credential is dropped for a Gen1 and a Gen2 request alike. Only the Gen2
    transport keeps the MAC of an address: a Gen1 is asked before each request.
    """

    def __init__(
        self,
        authentication_service: AuthenticationService,
        protected_ttl_seconds: int = PROTECTED_TTL_SECONDS,
    ) -> None:
        self._authentication_service = authentication_service
        self._protected_ttl = protected_ttl_seconds
        self._macs: dict[str, str] = {}
        self._protected_since: dict[str, float] = {}
        self._credentials: dict[str, Credential] = {}
        self._changes: Counter[str] = Counter()

    def learn(self, ip: str, mac: object) -> str | None:
        """Record the MAC the Gen2 device at ``ip`` reported, normalized.

        A reply that holds no MAC leaves none recorded: the one recorded
        before may belong to another device.
        """
        normalized = reported_mac(mac)
        if normalized is None:
            self._macs.pop(ip, None)
        else:
            self._macs[ip] = normalized
        return normalized

    def mac(self, ip: str) -> str | None:
        return self._macs.get(ip)

    def mark_protected(self, ip: str) -> None:
        self._protected_since[ip] = time()

    def is_protected(self, ip: str) -> bool:
        since = self._protected_since.get(ip)
        if since is None:
            return False
        if time() - since > self._protected_ttl:
            # The MAC goes with the mark: after this long, another device may
            # hold the address, so the next challenge asks who is there.
            del self._protected_since[ip]
            self._macs.pop(ip, None)
            return False
        return True

    async def credential(self, mac: str) -> Credential | None:
        cached = self._credentials.get(mac)
        if cached is not None:
            return cached
        changes = self._changes_to(mac)
        credential = await self._authentication_service.resolve_credentials(mac)
        # A credential changed while this one was being read may be this one,
        # so it is used for this request and read again for the next.
        if credential is not None and changes == self._changes_to(mac):
            self._credentials[mac] = credential
        return credential

    def forget(self, ip: str) -> None:
        """Drop what is known about ``ip`` after it refused its credential.

        Another device may hold the address now, so the next request asks who
        is there and reads that device's credential again.
        """
        self._protected_since.pop(ip, None)
        mac = self._macs.pop(ip, None)
        if mac is not None:
            self._changes[mac] += 1
            self._credentials.pop(mac, None)

    def forget_credential(self, mac: str) -> None:
        """Drop a credential that was created, changed or deleted.

        The global credential may be the one cached for any device, so a change
        to it drops them all.
        """
        mac = normalize_mac(mac)
        self._changes[mac] += 1
        if mac == GLOBAL_CREDENTIAL:
            self._credentials.clear()
            return
        self._credentials.pop(mac, None)

    def _changes_to(self, mac: str) -> tuple[int, int]:
        """How often the credential a device would get has changed so far."""
        return self._changes[mac], self._changes[GLOBAL_CREDENTIAL]


def device_info_mac(device_info: dict[str, Any]) -> object:
    """What a Gen2 ``Shelly.GetDeviceInfo`` reply gives as the MAC, if anything.

    Some firmware reports it only as the last part of the device id.
    """
    if device_info.get("mac"):
        return device_info["mac"]
    device_id = device_info.get("id")
    if isinstance(device_id, str) and "-" in device_id:
        return device_id.split("-")[-1]
    return None


def reported_mac(mac: object) -> str | None:
    """The normalized MAC in a device reply, or None when it holds none.

    The value comes straight from a device, so anything that is not a MAC,
    the name of the global credential included, is refused.
    """
    if not isinstance(mac, str):
        return None
    normalized = normalize_mac(mac)
    if normalized == GLOBAL_CREDENTIAL or not is_valid_mac(normalized):
        return None
    return normalized

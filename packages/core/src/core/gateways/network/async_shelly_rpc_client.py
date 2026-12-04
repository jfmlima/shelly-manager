import logging
import time
import uuid
from typing import Any

import httpx
from httpx._client import UseClientDefault
from httpx._types import AuthTypes

from core.domain.credentials import Credential
from core.domain.entities.exceptions import (
    DeviceAuthenticationError,
    DeviceCommunicationError,
    DeviceUnreachableError,
)

from ..device_identity import DeviceIdentity
from .network import RpcNetworkGateway
from .rpc_envelope import RpcError, rpc_result
from .shelly_digest_auth import ShellyDigestAuth

logger = logging.getLogger(__name__)


class AsyncShellyRPCClient(RpcNetworkGateway):

    def __init__(
        self,
        identity: DeviceIdentity,
        session: httpx.AsyncClient | None = None,
        timeout: float = 3.0,
        connect_timeout: float = 2.0,
        max_connections: int | None = None,
        verify: bool | None = None,
    ):
        self.timeout = timeout
        self._connect_timeout = connect_timeout
        if session is not None:
            self._session = session
        else:
            # Default pool comfortably exceeds the 200 max_workers ceiling so a
            # high-concurrency scan isn't throttled by httpx's default of 100.
            pool = max_connections or 256
            self._session = httpx.AsyncClient(
                timeout=self._build_timeout(timeout),
                limits=httpx.Limits(
                    max_connections=pool,
                    max_keepalive_connections=max(1, pool // 2),
                ),
                verify=True if verify is None else verify,
            )
        self._identity = identity
        self._closed = False
        self._digest_auths: dict[str, tuple[Credential, ShellyDigestAuth]] = {}

    def _build_timeout(self, timeout: float) -> httpx.Timeout:
        """Build an httpx timeout with a short, capped connect phase.

        A subnet scan is dominated by dead IPs, which block on the TCP
        connect. Capping ``connect`` lets those fail fast while present
        devices still get the full ``timeout`` read window.
        """
        return httpx.Timeout(timeout, connect=min(timeout, self._connect_timeout))

    async def make_rpc_request(
        self,
        ip: str,
        method: str,
        params: dict[str, Any] | None = None,
        auth: tuple[str, str] | None = None,
        timeout: float = 3.0,
    ) -> tuple[dict[str, Any], float]:
        """Make an RPC request to a Shelly device.

        Args:
            ip: Device IP address
            method: RPC method name
            params: Optional method parameters
            auth: Optional explicit auth credentials (username, password)
            timeout: Request timeout in seconds

        Returns:
            Tuple of (response_data, elapsed_time)

        Raises:
            DeviceCommunicationError: On network errors or an unreadable reply
            DeviceAuthenticationError: On authentication failures
        """
        start_total_time = time.time()  # Capture start time for total duration
        url = f"http://{ip}/rpc"
        payload: dict[str, Any] = {"id": str(uuid.uuid4()), "method": method}
        if params:
            payload["params"] = params

        headers = {"Content-Type": "application/json"}

        # Resolve authentication
        req_auth = await self._resolve_authentication(ip, auth, timeout)

        # Execute request
        response, _ = await self._execute_http_request(
            url, payload, headers, timeout=timeout, auth=req_auth
        )

        # Handle 401 authentication challenge
        if response.status_code == 401:
            if auth is not None:
                raise DeviceAuthenticationError(
                    ip, "Authentication failed with the supplied credentials"
                )
            response = await self._handle_auth_challenge(
                ip, url, payload, headers, timeout, had_auth=req_auth is not None
            )

        # Calculate total response time after all attempts
        response_time = time.time() - start_total_time

        if response.status_code != 200:
            raise DeviceCommunicationError(
                ip, f"HTTP {response.status_code}: {response.text}"
            )

        try:
            data = response.json()
        except ValueError as e:
            raise DeviceCommunicationError(ip, "Reply is not JSON") from e
        if not isinstance(data, dict):
            raise DeviceCommunicationError(ip, "Reply is not a JSON object")
        return data, response_time

    async def close(self) -> None:
        if not self._closed:
            await self._session.aclose()
            self._closed = True

    async def _resolve_authentication(
        self, ip: str, explicit_auth: tuple[str, str] | None, timeout: float
    ) -> httpx.Auth | None:
        """Resolve authentication for a device request.

        Args:
            ip: Device IP address
            explicit_auth: Explicit credentials tuple (username, password) or None
            timeout: Request timeout

        Returns:
            httpx.Auth instance or None
        """
        if explicit_auth is not None:
            return ShellyDigestAuth(
                username=explicit_auth[0], password=explicit_auth[1]
            )

        if not self._identity.is_protected(ip):
            return None

        mac = await self._ensure_mac(ip, timeout)
        if mac:
            return await self._digest_auth(mac)

        return None

    async def _digest_auth(self, mac: str) -> ShellyDigestAuth | None:
        """The digest signer for a device, or None with no credential for it.

        The signer is kept for as long as the credential is the same one: it
        holds the device's last challenge, which lets the next request go out
        signed instead of being refused first.
        """
        credential = await self._identity.credential(mac)
        if credential is None:
            self._digest_auths.pop(mac, None)
            return None

        held = self._digest_auths.get(mac)
        if held is not None and held[0] is credential:
            return held[1]

        digest_auth = ShellyDigestAuth(
            username=credential.username, password=credential.password
        )
        self._digest_auths[mac] = (credential, digest_auth)
        return digest_auth

    async def _execute_http_request(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
        auth: httpx.Auth | None = None,
        timeout: float = 3.0,
    ) -> tuple[httpx.Response, float]:
        """Execute HTTP POST request and track timing.

        Args:
            url: Request URL
            payload: JSON payload
            headers: HTTP headers
            auth: Authentication instance
            timeout: Request timeout

        Returns:
            Tuple of (response, elapsed_time)
        """
        start_time = time.time()
        auth_param: AuthTypes | UseClientDefault = (
            auth if auth is not None else httpx.USE_CLIENT_DEFAULT
        )
        try:
            response = await self._session.post(
                url,
                json=payload,
                headers=headers,
                auth=auth_param,
                timeout=self._build_timeout(timeout),
            )
            elapsed = time.time() - start_time
            return response, elapsed
        except (httpx.RequestError, httpx.InvalidURL) as e:
            elapsed = time.time() - start_time
            # Extract IP from URL for error context
            ip = url.replace("http://", "").replace("/rpc", "")
            # Connect-level failures mean nothing is listening at this address.
            # Flag them so callers can skip the (expensive) legacy fallback probe.
            # PoolTimeout is deliberately excluded: it signals local pool
            # exhaustion, not an unreachable host, so it must not skip fallback.
            detail = str(e) or type(e).__name__
            if isinstance(e, httpx.ConnectError | httpx.ConnectTimeout):
                raise DeviceUnreachableError(ip, detail) from e
            raise DeviceCommunicationError(ip, detail) from e

    async def _handle_auth_challenge(
        self,
        ip: str,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
        timeout: float,
        had_auth: bool,
    ) -> httpx.Response:
        """Handle 401 authentication challenge and retry.

        Args:
            ip: Device IP address
            url: Request URL
            payload: JSON payload
            headers: HTTP headers
            timeout: Request timeout
            had_auth: Whether the original request included auth

        Returns:
            Response from retry attempt

        Raises:
            Exception if authentication fails
        """
        if had_auth:
            # If we already had auth and still got 401, it's a real failure
            logger.warning("Authentication failed for %s even with credentials", ip)
            # Another device may now hold this IP, so ask who is there again.
            self._identity.forget(ip)
            raise DeviceAuthenticationError(
                ip, "Authentication failed with stored credentials"
            )

        logger.debug("Received auth challenge from %s", ip)
        mac = await self._ensure_mac(ip, timeout)
        if not mac:
            raise DeviceAuthenticationError(
                ip, "Could not resolve device MAC address for credential lookup"
            )
        # Marked only now: a device that names no MAC here is a Gen1, and
        # marking it would cost a wasted probe before each later request.
        self._identity.mark_protected(ip)

        digest_auth = await self._digest_auth(mac)
        if not digest_auth:
            raise DeviceAuthenticationError(ip, "No credentials stored for this device")

        logger.debug("Retrying with DigestAuth for %s", mac)
        response, _ = await self._execute_http_request(
            url, payload, headers, auth=digest_auth, timeout=timeout
        )

        if response.status_code == 401:
            logger.warning("Authentication failed on retry for %s", ip)
            # Another device may now hold this IP, so ask who is there again.
            self._identity.forget(ip)
            raise DeviceAuthenticationError(ip, "Invalid credentials for device")

        return response

    async def _ensure_mac(self, ip: str, timeout: float) -> str | None:
        """The MAC of the Gen2 device at ``ip``, asking the device if needed."""
        known = self._identity.mac(ip)
        if known is not None:
            return known
        return self._identity.learn(ip, await self._probe_mac(ip, timeout))

    async def _probe_mac(self, ip: str, timeout: float) -> Any:
        """What the device reports as its MAC, or None when it reports none."""
        payload = {"id": str(uuid.uuid4()), "method": "Shelly.GetDeviceInfo"}
        logger.debug("Probing MAC address for %s", ip)
        try:
            response, _ = await self._execute_http_request(
                f"http://{ip}/rpc",
                payload,
                {"Content-Type": "application/json"},
                timeout=timeout,
            )
            if response.status_code != 200:
                return None
            frame = response.json()
            # A frame without a result still has an id: the request's own.
            if not isinstance(frame, dict) or "result" not in frame:
                return None
            result = rpc_result(frame)
        except (DeviceCommunicationError, RpcError, ValueError):
            return None

        if not isinstance(result, dict):
            return None
        if result.get("mac"):
            return result["mac"]
        device_id = result.get("id")
        if isinstance(device_id, str) and "-" in device_id:
            return device_id.split("-")[-1]
        return None

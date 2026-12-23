# Shelly Manager API

REST API server for Shelly Manager built with Litestar.

## Features

- HTTP REST API for device management
- OpenAPI documentation at `/docs`
- Request/response validation
- Health monitoring endpoint
- CORS support for web integration
- Device configuration backup & restore (encrypted snapshots)
- Docker deployment ready

## Quick Start

### Docker

```bash
# Run API server
docker run -p 8000:8000 \
  ghcr.io/jfmlima/shelly-manager-api:latest

# Visit API documentation
open http://localhost:8000/docs
```

### Local Development

```bash
# Install dependencies (from project root)
uv sync --package shelly-manager-api --extra dev

# Start development server
uv run --package shelly-manager-api python -m api.main

# API available at http://localhost:8000
# Docs available at http://localhost:8000/docs
```

## API Endpoints

### Health & Status

```bash
GET /api/health                    # Service health check
```

### Auth

See [Configuration](#configuration) for `SHELLY_AUTH_TOKEN`.

```bash
GET /api/auth/config                # {"enabled": bool} - always public
GET /api/auth/verify                # 200 with a valid token, 401 otherwise - gated like every other route below when a token is set
```

### Device Discovery

```bash
GET /api/devices/scan              # Scan network for devices
  ?targets=192.168.1.0/24          # Comma-separated targets
  &use_mdns=false                  # Use mDNS discovery
  &timeout=3.0                     # Seconds to wait for each device to answer
  &max_workers=50                  # Concurrent workers
  &include_failed=false            # Also list addresses that did not answer, with a reason
```

### Device Operations

```bash
GET /api/devices/{ip}/status       # Get device status

POST /api/devices/{ip}/update      # Update device firmware
  # Body: {"channel": "stable", "source": "internet"}
  #   channel: stable (default) or beta
  #   source:  internet (default) lets the device download from Shelly
  #            local serves the firmware from this manager instead

POST /api/devices/{ip}/reboot      # Reboot device

POST /api/devices/bulk             # Bulk operations (update, reboot, factory_reset)
  # Body: {"device_ips": ["192.168.1.100", "192.168.1.101"], "operation": "update",
  #        "channel": "stable", "source": "internet"}
  #   update takes the same channel and source fields as the single-device route

# Component Actions
GET /api/devices/{ip}/components/actions           # Discover available actions
POST /api/devices/{ip}/components/{id}/action      # Execute component action
```

### Firmware Store

Bundles the manager has downloaded for local updates. Devices fetch the download
route themselves and are not authenticated, so it must be reachable from the
device network.

```bash
GET    /api/firmware                  # List cached bundles
DELETE /api/firmware/{id}             # Delete a bundle and its file
GET    /api/firmware/{id}/download    # The zip a device fetches
```

### Configuration Backup & Restore

Per-device configuration snapshots, stored in the local database and encrypted with
`SHELLY_SECRET_KEY`. A backup captures every component's config (plus script code and
schedules) and is keyed by device MAC.

> **Backup/restore vs. bulk config:** restore applies one device's whole captured config to one
> device: the same device, to recover it, or another device of the same model, to clone it. The
> bulk restore does the same for several devices of that model.
> `POST /api/devices/bulk/config/apply` pushes one component config out to many devices. They
> cover different needs, so both are kept.

```bash
GET /api/backups                   # List backup summaries (newest first)
  ?device_mac=AABBCCDDEEFF          # Optional: filter by device MAC
  ?device_type=SNDM-0013US          # Optional: filter by device model
  ?exclude_mac=AABBCCDDEEFF         # Optional: leave out one device's backups

POST /api/backups                  # Capture a backup of a device
  # Body: {"device_ip": "192.168.1.100", "name": "before-upgrade"}

GET /api/backups/{id}              # Get a backup including its full snapshot

POST /api/backups/{id}/restore     # Restore a backup onto a device
  # Body: {"device_ip": "192.168.1.100",
  #        "component_keys": ["switch:0", "sys"],   # null = all except network types
  #        "allow_mac_mismatch": false,             # restore even if target MAC differs
  #        "allow_model_mismatch": false,           # restore even if model/profile differs
  #        "keep_target_identity": false,           # keep target's name, MQTT ids and KNX address
  #        "reboot": false}                          # reboot after a successful restore

POST /api/backups/{id}/restore/bulk # Restore a backup onto several devices of its model
  # Body: {"device_ips": ["192.168.1.100", "192.168.1.101"],
  #        "component_keys": ["switch:0", "sys"],   # null = all except network types
  #        "reboot": false}                          # reboot each device that was restored

DELETE /api/backups/{id}           # Delete a backup
```

Restore is per-component and **excludes network components (`wifi`/`eth`/`mqtt`/`ws`/`cloud`)
by default** to avoid locking the device off-network; pass their keys in `component_keys` to
include them.

Every restore checks the target's model and profile against the backup and answers `409` when
either differs, or when the target does not report one the backup has, unless
`allow_model_mismatch` is set. This also applies to a restore onto the
same device after its profile changed: change the profile back first, or pick a backup taken in
the current profile. The device profile itself is never restored. To clone onto another device
of the same model, set `allow_mac_mismatch` and `keep_target_identity`: the target keeps its own
device name, MQTT client id and topic prefix, and KNX address, and takes every other captured key.
Scripts are only restored onto a target that already has a script in the same slot.

A bulk restore always keeps each target's own device name, MQTT client id and topic prefix, and
KNX address. It refuses `wifi` and `eth` keys with `400`, because a static address in them would be
copied to every target, and a backup that has no model with `409`. It answers with one result per
target: a target that is unreachable, that has another model or profile, or that is a Gen1 device in
another relay/roller mode, gets a failed result with the reason, and the others are still restored.

Gen1 relay/roller/plug/i3 devices restore too, by replaying the raw `/settings` captured in the
snapshot over the legacy HTTP endpoints, including the device mode (relay/roller), which is
applied first and **reboots the device** when it differs from the backup (a bulk restore skips such
a device instead). Caveats: secrets are
never echoed by Gen1 (`GET /settings` omits the WiFi STA password and `mqtt_pass`), so a
`wifi`/`mqtt` restore re-applies everything *except* the password; device auth
(`/settings/login`), Gen1 `actions` and light-device (`Dimmer`/`Bulb`/`RGBW2`) configs are not
restored. A backup and a target of different generations are refused. See the core README for
the full list.

### Scheduled Backups

Run backups automatically on a schedule with optional retention. Schedules live in the database;
an in-process scheduler on the API server polls for due schedules and runs them. This relies on
the API running as a **single worker** (the default), since one scheduler instance must own the
timer. With multiple workers each one would run the scheduler and duplicate every backup.

```bash
GET /api/backup-schedules                  # List schedules (newest first)

POST /api/backup-schedules                 # Create a schedule
  # Body: {"name": "nightly",
  #        "every": "daily",                # or "interval_seconds": 21600 (exactly one)
  #        "target_ips": ["192.168.1.100"], # plus optional "target_macs" and
  #        "all_credentialed": false,       # "all_credentialed" (at least one target)
  #        "retention_keep_last": 7,        # optional retention
  #        "retention_max_age_days": 30}

GET /api/backup-schedules/{id}             # Get one schedule
PUT /api/backup-schedules/{id}             # Partial update
DELETE /api/backup-schedules/{id}          # Delete

POST /api/backup-schedules/{id}/enable     # Enable
POST /api/backup-schedules/{id}/disable    # Disable
POST /api/backup-schedules/{id}/run        # Run now, ignoring the next run time
```

Targets are the union of `target_ips` (single IPs, or ranges/CIDR that are scanned for live
devices at run time), `target_macs` (each resolved to an IP through the device's last-seen
address), and `all_credentialed` (every device with stored credentials). A MAC with no known IP
is reported as skipped, not failed. Retention only prunes scheduled snapshots, so manual backups
are never removed by a schedule. A missed run fires once on catch-up rather than backfilling.

### Component Actions

The Component Actions system provides dynamic action discovery and execution for individual device components.

#### Discovery

```bash
GET /api/devices/{ip}/components/actions    # Get all available actions for device
```

#### Execute Component Action

```bash
POST /api/devices/{ip}/components/{component_id}/action
```

### Credentials Management

For password-protected Shelly Gen2 devices. Requires `SHELLY_SECRET_KEY` environment variable.

```bash
GET /api/credentials                # List stored credentials (passwords hidden)
POST /api/credentials               # Set/update device credentials
  # Body: {"mac": "AABBCCDDEEFF", "password": "secret", "username": "admin"}
DELETE /api/credentials/{mac}       # Delete stored credentials
```

### Monitoring

```bash
GET /api/health
```

## Examples

### Device Scan

```bash
curl "http://localhost:8000/api/devices/scan?targets=192.168.1.1-10"
```

Add `include_failed=true` to also get the addresses that did not answer. Each comes back
with status `unreachable` (nothing accepted the connection) or `error` (something answered
but discovery failed) and the reason in `error_message`. The API log also prints one line
per scan with the counts, and a warning for every `error` address. An address that returns
no device is tried again after `NETWORK_RETRY_DELAY` seconds, `NETWORK_RETRY_ATTEMPTS`
times, so one lost packet does not hide a device.

The `timeout` parameter is how long the scan waits for a device to answer a request. The
TCP connect phase has its own cap, `NETWORK_CONNECT_TIMEOUT`, 2 seconds by default, and a
larger `timeout` does not raise it. A device that answers direct requests but goes missing
from scans on a congested network may need a higher cap.

**Response:**

```json
[
  {
    "ip": "192.168.1.100",
    "status": "online",
    "device_type": "SHSW-PM",
    "model_name": "Shelly 1PM",
    "device_name": "Living Room Light",
    "firmware_version": "20230913-112003",
    "available_firmware_version": "1.2.0",
    "response_time": 0.123,
    "last_seen": "2024-01-15T10:30:00Z"
  }
]
```

### Device Update

```bash
curl -X POST http://localhost:8000/api/devices/192.168.1.100/update \
  -H "Content-Type: application/json" \
  -d '{"channel": "stable"}'
```

**Response:**

```json
{
  "ip": "192.168.1.100",
  "success": true,
  "message": "Update executed successfully on shelly",
  "action_type": "shelly.Update",
  "channel": "stable",
  "source": "internet"
}
```

For a device with no internet access, ask the manager to serve the firmware.
It downloads the official bundle once, keeps it, and hands the device a URL on
this host. Requires `SHELLY_FIRMWARE_ADVERTISED_BASE_URL`.

```bash
curl -X POST http://localhost:8000/api/devices/192.168.1.100/update \
  -H "Content-Type: application/json" \
  -d '{"source": "local"}'
```

### Component Actions Examples

#### Discover Device Actions

```bash
curl "http://localhost:8000/api/devices/192.168.1.100/components/actions"
```

**Response Example:**

```json
{
  "device_ip": "192.168.1.100",
  "components": [
    {
      "component_id": "switch:0",
      "component_type": "switch",
      "available_actions": [
        {
          "action": "toggle",
          "description": "Toggle switch state",
          "parameters": {}
        },
        {
          "action": "turn_on",
          "description": "Turn switch on",
          "parameters": {}
        }
      ]
    }
  ]
}
```

#### Toggle a Switch

```bash
curl -X POST "http://localhost:8000/api/devices/192.168.1.100/components/switch:0/action" \
  -H "Content-Type: application/json" \
  -d '{"action": "toggle", "params": {}}'
```

**Request Body:**

```json
{
  "action": "toggle",
  "params": {}
}
```

**Response:**

```json
{
  "ip": "192.168.1.100",
  "component_id": "switch:0",
  "action": "toggle",
  "success": true,
  "result": {
    "new_state": "on"
  }
}
```

#### Open a Cover

```bash
curl -X POST "http://localhost:8000/api/devices/192.168.1.100/components/cover:0/action" \
  -H "Content-Type: application/json" \
  -d '{"action": "open", "params": {}}'
```

### Credentials Management Examples

#### Set Device Credentials

```bash
curl -X POST "http://localhost:8000/api/credentials" \
  -H "Content-Type: application/json" \
  -d '{"mac": "AABBCCDDEEFF", "password": "mypassword", "username": "admin"}'
```

**Response:**

```json
{
  "mac": "AABBCCDDEEFF",
  "username": "admin",
  "last_seen_ip": null
}
```

#### List Stored Credentials

```bash
curl "http://localhost:8000/api/credentials"
```

**Response:**

```json
[
  {
    "mac": "AABBCCDDEEFF",
    "username": "admin",
    "last_seen_ip": "192.168.1.100"
  }
]
```

#### Delete Credentials

```bash
curl -X DELETE "http://localhost:8000/api/credentials/AABBCCDDEEFF"
```

### Backup & Restore Examples

#### Capture a Backup

```bash
curl -X POST "http://localhost:8000/api/backups" \
  -H "Content-Type: application/json" \
  -d '{"device_ip": "192.168.1.100", "name": "before-upgrade"}'
```

**Response:**

```json
{
  "id": 1,
  "device_mac": "AABBCCDDEEFF",
  "device_ip": "192.168.1.100",
  "device_name": "Living Room Light",
  "generation": "gen2",
  "name": "before-upgrade",
  "source": "manual",
  "size_bytes": 2048,
  "created_at": 1718800000
}
```

#### Restore a Backup

```bash
curl -X POST "http://localhost:8000/api/backups/1/restore" \
  -H "Content-Type: application/json" \
  -d '{"device_ip": "192.168.1.100", "component_keys": ["switch:0", "sys"]}'
```

**Response:**

```json
{
  "success": true,
  "device_ip": "192.168.1.100",
  "backup_id": 1,
  "total": 2,
  "succeeded": 2,
  "failed": 0,
  "skipped": 0,
  "components": [
    { "key": "switch:0", "action": "SetConfig", "success": true },
    { "key": "sys", "action": "SetConfig", "success": true }
  ]
}
```

### Error Response

```json
{
  "detail": "Device not reachable",
  "status_code": 404,
  "ip": "192.168.1.100"
}
```

## Configuration

### Environment Variables

| Variable             | Default       | Description                |
| -------------------- | ------------- | -------------------------- |
| `HOST`               | `0.0.0.0`     | API server host, all interfaces by default |
| `PORT`               | `8000`        | API server port            |
| `DEBUG`              | `false`       | Enable debug mode          |
| `SHELLY_SECRET_KEY`  | (required)    | Fernet key for credential encryption. Generate with: `openssl rand -base64 32 \| tr '+/' '-_'` |
| `SHELLY_AUTH_TOKEN`  | (none, auth disabled) | Optional shared auth token. When set, every route except `/api/health`, `/api/auth/config`, `/docs` (+ `/docs/openapi.json`) and `/api/firmware/{id}/download` (devices fetch it and cannot send the token) requires `Authorization: Bearer <token>`. Use a long random value; `/api/auth/verify` is not rate limited |
| `SHELLY_BACKUP_SCHEDULER_ENABLED` | `true` | Run the in-process scheduled-backup poller |
| `SHELLY_BACKUP_POLL_INTERVAL_SECONDS` | `60` | How often the scheduler checks for due backups |
| `SHELLY_FIRMWARE_ADVERTISED_BASE_URL` | (none) | URL devices use to reach this API, e.g. `http://192.168.1.50:8000`. Required for local updates; it cannot be guessed |
| `SHELLY_DATA_DIR` | `/data` in the image, `./data` otherwise | Directory holding the SQLite database (`data.db`) |
| `SHELLY_FIRMWARE_DIR` | `/data/firmware` in the image, `./data/firmware` otherwise | Where downloaded firmware bundles are kept |
| `SHELLY_FIRMWARE_INDEX_URL` | `https://updates.shelly.cloud/update` | Where published firmware is looked up, by the app name a device reports |
| `SHELLY_FIRMWARE_ALLOWED_DOWNLOAD_HOSTS` | `shelly.cloud` | Comma separated hosts firmware may be downloaded from, matched exactly or as a parent domain and re-checked on every redirect. `*` accepts any host |
| `SHELLY_FIRMWARE_VERIFY_SSL` | `false` | Verify TLS when talking to the firmware index and CDN. Off by default because Shelly signs those hosts with a private CA absent from public trust stores; devices verify firmware signatures themselves |
| `NETWORK_TIMEOUT` | `3.0` | Default seconds to wait for a device to answer a request |
| `NETWORK_CONNECT_TIMEOUT` | `2.0` | Seconds to wait for a device to accept a TCP connection. Keeps dead addresses cheap in a subnet scan. A scan's `timeout` does not raise it |
| `NETWORK_RETRY_ATTEMPTS` | `1` | Extra attempts for a scanned address that returns no device. Each one costs another connect timeout on a dead address, so a subnet scan takes about twice as long as with `0` |
| `NETWORK_RETRY_DELAY` | `0.5` | Seconds to wait before the next attempt |
| `LOG_LEVEL` | `INFO` | Log level of the manager's own loggers. `DEBUG` prints why each scanned address was skipped |

`SHELLY_SECRET_KEY` also encrypts configuration **backup snapshots** at rest. Backups are
stored in the local database (`{data_dir}/data.db`); rotating the key makes existing snapshots
undecryptable. Set `SHELLY_BACKUP_SCHEDULER_ENABLED=false` to turn off automated backups while
still managing schedules through the API.

Both directories are created on first use and both need to survive a restart, so mount a
volume at `/data` when running this image. Without one they belong to the container, and
replacing it resets the database and empties the firmware cache. A named volume inherits the
image's ownership; a bind mounted host directory does not, so `chown 10001:10001` it before
first start or the API cannot write to it. Packaged builds set their own path: the Unraid
image uses `/config`, the Home Assistant add-on uses the add-on data volume, and neither
needs a mount configured by hand.

## Docker Deployment

### Basic Deployment

```bash
docker run -d \
  --name shelly-manager-api \
  -p 8000:8000 \
  -e HOST=0.0.0.0 \
  -e PORT=8000 \
  -e SHELLY_SECRET_KEY="your-generated-key" \
  -v shelly-manager-data:/data \
  ghcr.io/jfmlima/shelly-manager-api:latest
```

### Docker Compose

```yaml
services:
  api:
    image: ghcr.io/jfmlima/shelly-manager-api:latest
    ports:
      - "8000:8000"
    environment:
      - HOST=0.0.0.0
      - PORT=8000
      - DEBUG=false
      - SHELLY_SECRET_KEY=your-generated-key
    volumes:
      - shelly-manager-data:/data
    restart: unless-stopped

volumes:
  shelly-manager-data:
```

Add `SHELLY_AUTH_TOKEN` to either example to require a bearer token on every request except
`/api/health`, `/api/auth/config`, `/docs` and `/api/firmware/{id}/download`, which devices fetch
without a token. It's optional and off by default; the Web UI shows a login page for it automatically
when it's set. Use a long random value (e.g. `openssl rand -base64 32`).

### Health Check

```yaml
healthcheck:
  test: ["CMD-SHELL", "curl -f http://localhost:8000/api/health || exit 1"]
  interval: 30s
  timeout: 10s
  retries: 3
  start_period: 40s
```

## Development

### Local Development Setup

```bash
# From project root
cd shelly-manager

# Install with development dependencies
uv sync --package shelly-manager-api --extra dev

# Run with auto-reload
uv run --package shelly-manager-api python -m api.main

# Run tests
uv run --package shelly-manager-api pytest packages/api/tests/ -v

# Run linting
uv run ruff check packages/api/
uv run mypy packages/api/src/api
```

### API Documentation Development

The API uses Litestar's built-in OpenAPI generation:

- **Interactive Docs**: http://localhost:8000/docs (Swagger UI)
- **OpenAPI Spec**: http://localhost:8000/schema/openapi.json

### Adding New Endpoints

1. **Create Controller**: Add to `packages/api/src/api/controllers/`
2. **Define DTOs**: Add request/response models to `packages/api/src/api/presentation/dto/`
3. **Add Route**: Register controller in `packages/api/src/api/main.py`
4. **Add Tests**: Create tests in `packages/api/tests/`

Example controller:

```python
from litestar import Controller, get
from api.presentation.dto.responses import CredentialResponse

class CredentialController(Controller):
    path = "/credentials"

    @get("/{mac:str}")
    async def get_credential(self, mac: str) -> CredentialResponse:
        # Implementation here
        pass
```

### Testing

```bash
# Run all API tests
make test-api

# Run specific test files
uv run --package shelly-manager-api pytest packages/api/tests/unit/controllers/ -v

# Run with coverage
uv run --package shelly-manager-api pytest packages/api/tests/ --cov=api --cov-report=html
```

## Architecture

The API follows Clean Architecture principles:

```
packages/api/src/api/
├── controllers/           # HTTP request handlers
├── dependencies/          # Dependency injection container
├── main.py               # Application entry point
└── presentation/
    ├── dto/              # Data Transfer Objects
    └── serializers/      # Response serialization
```

### Dependencies

- **Litestar**: Modern async web framework
- **Pydantic**: Data validation and serialization
- **uvicorn**: ASGI server
- **Core Package**: Business logic and domain models

## Troubleshooting

### Common Issues

1. **Port already in use**: Change `PORT` environment variable
3. **CORS errors**: Configure CORS settings for your web UI domain
4. **Health check failures**: Verify API is responding on configured port

### Debug Mode

Enable debug mode for detailed error messages:

```bash
docker run -p 8000:8000 \
  -e DEBUG=true \
  ghcr.io/jfmlima/shelly-manager-api:latest
```

### Logs

```bash
# View container logs
docker logs shelly-manager-api

# Follow logs in real-time
docker logs -f shelly-manager-api
```

## Additional Resources

- **Main Documentation**: [../../README.md](../../README.md)
- **Development Guide**: [../../DEVELOPMENT.md](../../DEVELOPMENT.md)
- **Core Package**: [../core/README.md](../core/README.md)
- **CLI Package**: [../cli/README.md](../cli/README.md)

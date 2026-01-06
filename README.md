# Massdns Resolver Service with Mullvad VPN

A secure, Dockerized HTTP service that resolves domains using `massdns` routed through a Mullvad VPN tunnel. This project ensures all DNS traffic is strictly contained within the VPN, preventing ISP leaks.

## Features

*   **VPN Enforced**: Requires active WireGuard connection to Mullvad before services start.
*   **Leak Protection**: Firewall rules and startup checks (`check_connection.sh`) prevent traffic leaks.
*   **Scalable**: Interactive deployment wizard to provision multiple instances with distinct exit nodes.
*   **API Driven**: Simple REST API for uploading domain lists and retrieving results (`.resolved` and `.unresolved` files).
*   **Privacy Preserved**: Supports `hijack_dns=false` to bypass Mullvad's DNS interception and use custom resolvers (e.g., 1.1.1.1) securely through the tunnel.

---

## Deployment Guide

### Prerequisites
*   Docker & Docker Compose.
*   A **Mullvad Account Number**.
*   `wireguard-tools` (optional, for local key generation if running script locally).

### Step 1: Interactive Configuration
Use the included wizard to configure your instances. This tool handles authentication, country/relay selection, and key registration.

```bash
python3 deploy.py
```

1.  Enter your Mullvad Account Number.
2.  **Device Management**: The script automatically fetches your active devices and deletes unused ones to respect the 5-device limit (Note: "cuddly pup" is excluded from deletion).
3.  **Select Instances**: Choose the number of resolver instances to run.
4.  **Select Relays**: For each instance, choose a Country and a specific Relay (Exit Node) based on bandwidth capacity.
5.  **Provisioning**: The script registers new keys with `hijack_dns=false` and generates `docker-compose.generated.yml`.

### Step 2: Start Services
Deploy the generated configuration:

```bash
docker compose -f docker-compose.generated.yml build
docker compose -f docker-compose.generated.yml up -d
```

---

## Usage Guide

Each instance listens on a unique port starting from `8000` (e.g., 8000, 8001, 8002...).

### API Endpoints
(Replace `localhost:8000` with the appropriate instance address)

#### 1. Upload Domain List
```bash
curl -X POST -H "x-auth-token: secure-token-123" \
  -F "file=@domains.txt" \
  http://localhost:8000/upload
```
*   **Input**: Text file with one domain per line.
*   **Output**: JSON with `job_id`.

#### 2. Check Job Status
```bash
curl -H "x-auth-token: secure-token-123" \
  http://localhost:8000/status/{job_id}
```
*   Returns: `queued`, `in_progress`, or `done`.

#### 3. Download Results
Once status is `done`:
```bash
# Resolved Domains
curl -H "x-auth-token: secure-token-123" -O -J http://localhost:8000/download/{job_id}/resolved

# Unresolved Domains
curl -H "x-auth-token: secure-token-123" -O -J http://localhost:8000/download/{job_id}/unresolved
```

### Interactive Shell Access
To debug or explore a running container, start an interactive session:

```bash
# Replace 'resolver-se-got-wg-004-1' with your actual container name
docker exec -it resolver-se-got-wg-004-1 /bin/bash
```

Inside the container, you can manually run checks or inspect files in `/app`.

---

## Verification

The service includes a startup script `check_connection.sh` that verifies:
1.  **VPN Interface**: `wg0` is up.
2.  **Connectivity**: Can reach Mullvad API (`am.i.mullvad.net`).
3.  **DNS Routing**: Confirms **Bypass** by ensuring queries to 1.1.1.1, 8.8.8.8, and 9.9.9.9 return *different* IPs. (If intercepted, they would typically return the same Mullvad resolver IP).

Check logs to verify the tunnel status:
```bash
docker compose -f docker-compose.generated.yml logs -f
```

**Look for:**
*   `[PASS] Connected to Mullvad VPN.`
*   `[PASS] DNS results differ across providers. Bypass confirmed.`

---

## Implementation Details

### Architecture
*   **Backend**: Python (FastAPI).
*   **Worker**: Background task executing `massdns` binaries via `subprocess`.
*   **Network**:
    *   Container runs in `privileged` mode with specific `sysctls` to allow WireGuard interface creation (`wg-quick`).
    *   No sidecars needed; `wg-quick` runs directly in the application container entrypoint.

### Bypass DNS Hijacking
Mullvad typically intercepts all UDP/53 traffic. This project bypasses it by:
1.  Registering the WireGuard key via API with `{"hijack_dns": false}`.
2.  This disables the server-side firewall rule at the Mullvad exit node that redirects port 53.
3.  We can then query public resolvers (like 1.1.1.1) directly through the tunnel.

### Scaling & Device Limit
`deploy.py` manages the Mullvad device lifecycle:
*   **Limit**: Mullvad allows 5 devices per account.
*   **Logic**: The script fetches all devices, preserves those in the `EXCLUSION_LIST`, and deletes the rest before provisioning new ones.
*   **Config**: It cleans the local `wgconfs/` directory to prevent stale config usage.

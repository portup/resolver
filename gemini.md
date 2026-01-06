# Massdns Resolver Project Documentation

**Note: This document must be maintained and kept up-to-date. All content must be in English.**

## Project Overview
We are building a DNS resolver service using `massdns`. The service will be exposed via an HTTP API secured by an authentication token. It runs inside a Docker container connected to Mullvad VPN, ensuring all DNS traffic goes through the tunnel explicitly.

**Backend Language**: Python

## Requirements

### API Endpoints
1.  **POST /upload**: Accepts a file containing domains to resolve.
    *   **Response**: Returns a job ID (promise-like status tracker).
    *   **Security**: Requires Auth Token.
2.  **GET /status/:id**: Check the status of the resolution job.
    *   **States**: `queued`, `in_progress`, `done`.
    *   **Response (when done)**: Links to download results.
3.  **GET /download/:file**: Download `.resolved` or `.unresolved` files.

### Backend Logic
*   **Tool**: `massdns`
*   **Process**:
    *   Accept input file.
    *   Result file names: `[original_name].resolved` and `[original_name].unresolved`.
    *   Run massdns for record types: A, MX, NS, CNAME.
    *   Command template: `/usr/sbin/massdns -q -t "$type" --flush -c 5 -r /app/resolver.txt $split_file -o S -w $resolvedfile 2>&1 >/dev/null`
*   **Split Logic**: If files are large, they may need splitting (referenced as `$split_file`).

### Infrastructure (Priority 1)
*   **Container**: Docker
*   **Network**: Connected to Mullvad VPN (Wireguard).
*   **Constraint**: DNS requests must NOT be hijacked by Mullvad's local DNS; they must traverse the tunnel to the specified resolvers in `resolver.txt`.

## Implementation Details

### Stack
*   **Language**: Python (FastAPI/Flask).
*   **Container**: `python:3.9-slim-bullseye` (or similar).
*   **VPN**: Wireguard (`wg-quick`).

### Docker Strategy
1.  **Base Image**: Python base with build tools for `massdns` (if compiling) or copy binary.
2.  **Network**:
    *   Install `wireguard-tools`.
    *   Entrypoint script initializes `wg0` interface using the config file from `wgconfs`.
    *   Verify connection before starting the Python app.
    *   Routing rules to force DNS (UDP 53) through the VPN interface if needed, or rely on `massdns` sending packets to IPs routed via VPN.

### Massdns Integration
*   Binary is provided in `massdns/` folder.
*   Python will use `subprocess` to execute `massdns`.
*   Job queue: Simple in-memory or file-based queue for MVP.

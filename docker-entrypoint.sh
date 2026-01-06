#!/bin/bash
set -e

# Turn on Bash's job control
set -m

echo "Starting Docker Entrypoint..."

# Check if Wireguard config exists
if [ -f /etc/wireguard/wg0.conf ]; then
    echo "Wireguard config found. Bringing up wg0 interface..."
    wg-quick up wg0
    
    echo "Checking connection..."
    # Give it a second to handshake
    sleep 2
    
    # Run the comprehensive connection check script
    chmod +x /app/check_connection.sh
    if /app/check_connection.sh; then
        echo "SUCCESS: VPN checks passed."
    else
        echo "CRITICAL FAILURE: VPN connection checks failed. The container will exit to prevent leaks."
        exit 1
    fi
else
    echo "WARNING: No Wireguard config found at /etc/wireguard/wg0.conf. VPN will not be active."
fi

# Exec the passed command (starts the Python app)
echo "Starting application: $@"
exec "$@"

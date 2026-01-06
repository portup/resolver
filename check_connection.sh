#!/bin/bash

# Configuration
CHECK_URL="https://am.i.mullvad.net/connected"
JSON_URL="https://am.i.mullvad.net/json"
RESOLVER_IP="1.1.1.1"
EXPECTED_INTERFACE="wg0"

echo "Running Connection Check..."

# 1. Interface Check
if ! ip link show "$EXPECTED_INTERFACE" > /dev/null 2>&1; then
    echo "[FAIL] Interface $EXPECTED_INTERFACE does not exist."
    exit 1
fi
echo "[PASS] Interface $EXPECTED_INTERFACE exists."

# 2. Mullvad API Check (Verifies VPN IP)
RESPONSE=$(curl -s --connect-timeout 10 "$CHECK_URL")
if [[ "$RESPONSE" == *"You are connected"* ]]; then
    echo "[PASS] Mullvad API confirms connection."
else
    echo "[FAIL] Mullvad API check failed. Response: $RESPONSE"
    echo "       Detailed info:"
    curl -s --connect-timeout 5 "$JSON_URL" || echo "       (Could not fetch JSON info)"
    exit 1
fi

# 3. DNS / IP Leak Check
# 3. DNS Interception / Bypass Verification
echo "Verifying DNS Interception Bypass..."

# Resolve whoami.akamai.net using 3 different providers
RES_CF=$(dig @1.1.1.1 +short whoami.akamai.net +time=5 | tr -d '[:space:]"')
RES_GOOGLE=$(dig @8.8.8.8 +short whoami.akamai.net +time=5 | tr -d '[:space:]"')
RES_QUAD9=$(dig @9.9.9.9 +short whoami.akamai.net +time=5 | tr -d '[:space:]"')

echo " - Via 1.1.1.1 (Cloudflare): $RES_CF"
echo " - Via 8.8.8.8 (Google):     $RES_GOOGLE"
echo " - Via 9.9.9.9 (Quad9):      $RES_QUAD9"

if [ -z "$RES_CF" ] || [ -z "$RES_GOOGLE" ] || [ -z "$RES_QUAD9" ]; then
    echo "[FAIL] One or more DNS queries timed out. Connectivity issue?"
    exit 1
fi

# Logic: If interception is active, these will likely all resolve to the SAME IP (Mullvad's resolver).
# If bypass is working, they should be DIFFERENT (each provider's own exit).

if [ "$RES_CF" == "$RES_GOOGLE" ] || [ "$RES_CF" == "$RES_QUAD9" ] || [ "$RES_GOOGLE" == "$RES_QUAD9" ]; then
    echo "[FAIL] DNS results identical across different providers."
    echo "       This indicates Mullvad is INTERCEPTING DNS traffic."
    echo "       Please use 'deploy.py' to generate a config with hijack_dns=false."
    exit 1
else
    echo "[PASS] DNS results differ across providers. Bypass confirmed."
fi

# 4. Routing Check (Traceroute) - Informational / Heuristic
# We check if the route to 1.1.1.1 goes through the VPN interface.
# We look for the interface name in the route output.
ROUTE_INFO=$(ip route get $RESOLVER_IP)
if [[ "$ROUTE_INFO" == *"dev $EXPECTED_INTERFACE"* ]]; then
    echo "[PASS] Route to $RESOLVER_IP goes through $EXPECTED_INTERFACE."
else
    echo "[WARN] Route to $RESOLVER_IP does NOT appear to go through $EXPECTED_INTERFACE."
    echo "       Route info: $ROUTE_INFO"
    # Depending on strictness, we might want to fail here. 
    # For now, we will fail because the user explicitly asked to ensure traffic runs through the tunnel.
    exit 1
fi

echo "All checks passed. Secure connection established."
exit 0

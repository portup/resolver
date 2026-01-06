import os
import sys
import json
import subprocess
import urllib.request
import urllib.error
import shutil

# Configuration
WG_CONFS_DIR = "wgconfs"
EXCLUSION_LIST = ["cuddly pup"]  # Device names to NEVER delete

def run_command(cmd):
    return subprocess.check_output(cmd, shell=True).decode('utf-8').strip()

def api_request(url, method='GET', data=None, token=None):
    if data:
        encoded_data = json.dumps(data).encode('utf-8')
    else:
        encoded_data = None
        
    req = urllib.request.Request(url, data=encoded_data, method=method)
    req.add_header('Content-Type', 'application/json')
    req.add_header('Accept', 'application/json')
    if token:
        req.add_header('Authorization', f'Bearer {token}')
    
    try:
        with urllib.request.urlopen(req) as response:
            if response.status == 204: return None
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        print(f"API Error ({e.code}): {e.read().decode('utf-8')}")
        sys.exit(1)

def get_relays():
    try:
        url = "https://api.mullvad.net/www/relays/all/"
        with urllib.request.urlopen(url) as response:
            return json.loads(response.read().decode('utf-8'))
    except Exception as e:
        print(f"Failed to fetch relays: {e}")
        sys.exit(1)

def generate_wg_keys():
    priv = run_command("wg genkey")
    pub = run_command("echo '" + priv + "' | wg pubkey")
    return priv, pub

def clean_local_configs():
    print(f"Cleaning {WG_CONFS_DIR}...")
    if os.path.exists(WG_CONFS_DIR):
        shutil.rmtree(WG_CONFS_DIR)
    os.makedirs(WG_CONFS_DIR, exist_ok=True)

def manage_devices(token):
    print("Fetching active devices...")
    devices = api_request('https://api.mullvad.net/accounts/v1/devices', token=token)
    
    # Filter devices to delete
    to_delete = []
    print("\nCurrent Devices:")
    for d in devices:
        name = d.get('name', 'Unknown')
        pubkey = d.get('pubkey', 'Unknown')
        print(f" - {name} ({pubkey})")
        
        if name not in EXCLUSION_LIST:
            to_delete.append(d)
        else:
            print(f"   (Skipping deletion: '{name}' is in exclusion list)")

    if not to_delete:
        return

    print(f"\nFound {len(to_delete)} devices eligible for cleanup.")
    # Auto-delete to ensure space for new ones
    for d in to_delete:
        print(f"Deleting device '{d.get('name')}'...")
        # device is identified by pubkey usually? API docs say DELETE /devices/{id}
        # The ID is the device ID from the list response
        dev_id = d.get('id')
        api_request(f'https://api.mullvad.net/accounts/v1/devices/{dev_id}', method='DELETE', token=token)

def main():
    print("=== Mullvad Interactive Deploy Wizard ===")
    
    # Prerequisite Checks
    if os.system("which wg > /dev/null") != 0:
        print("Error: 'wireguard-tools' (wg) not found. Please install it.")
        sys.exit(1)

    # 1. Authentication
    account_number = input("Enter Mullvad Account Number: ").strip()
    if not account_number:
        print("Account number required.")
        sys.exit(1)
        
    print("Authenticating...")
    auth_resp = api_request('https://api.mullvad.net/auth/v1/token', method='POST', data={"account_number": account_number})
    token = auth_resp.get('access_token')
    if not token:
        print("Failed to get access token.")
        sys.exit(1)
        
    # 2. Cleanup
    clean_local_configs()
    manage_devices(token)

    # 3. Setup Instances
    try:
        num_instances = int(input("\nHow many instances do you want to deploy? "))
        if num_instances < 1: raise ValueError
    except ValueError:
        print("Invalid number.")
        sys.exit(1)

    print("Fetching available relays...")
    all_relays_flat = get_relays()
    
    # Filter for active WireGuard relays
    wg_relays = [r for r in all_relays_flat if r.get('type') == 'wireguard' and r.get('active')]
    
    if not wg_relays:
        print("Error: No active WireGuard relays found from API.")
        sys.exit(1)

    # Aggregate by country
    countries = {}
    for r in wg_relays:
        cc = r.get('country_code')
        cn = r.get('country_name')
        if cc not in countries:
            countries[cc] = {'name': cn, 'code': cc, 'relays': []}
        countries[cc]['relays'].append(r)

    sorted_countries = sorted(countries.values(), key=lambda x: x['name'])
    
    generated_configs = []

    for i in range(1, num_instances + 1):
        print(f"\n--- Configuring Instance {i}/{num_instances} ---")
        
        # Select Country
        print(f"\nAvailable Countries ({len(sorted_countries)}):")
        for idx in range(0, len(sorted_countries), 3):
            batch = sorted_countries[idx:idx+3]
            line = ""
            for c in batch:
                line += f"[{c['code']}] {c['name']:<20} "
            print(line)
            
        selected_country = None
        while not selected_country:
            c_code = input("\nEnter Country Code (e.g. 'se'): ").strip().lower()
            if c_code in countries:
                selected_country = countries[c_code]
            else:
                print("Invalid country code.")

        # Select Exit Relay
        print(f"\nAvailable Exits in {selected_country['name']}:")
        country_relays = selected_country['relays']
        country_relays.sort(key=lambda x: (x.get('city_name', ''), x.get('hostname', '')))
        
        print(f"{'IDX':<4} {'HOSTNAME':<20} {'CITY':<15} {'SPEED/BANDWIDTH'}")
        print("-" * 60)
        
        for idx, r in enumerate(country_relays):
            speed = f"{r.get('network_port_speed', 'N/A')} Gbps"
            print(f"[{idx+1:<2}] {r['hostname']:<20} {r.get('city_name', 'N/A'):<15} {speed}")
            
        selected_relay = None
        while not selected_relay:
            try:
                choice = int(input("\nSelect Exit Node Number: "))
                if 1 <= choice <= len(country_relays):
                    selected_relay = country_relays[choice - 1]
                else:
                    print("Invalid number.")
            except ValueError:
                print("Please enter a number.")
        
        print(f"Selected: {selected_relay['hostname']} ({selected_relay['ipv4_addr_in']})")
        
        # Provisioning
        print("Generating keys...")
        priv_key, pub_key = generate_wg_keys()
        
        print("Registering device (hijack_dns=false)...")
        device_data = {
            "pubkey": pub_key,
            "hijack_dns": False
        }
        
        dev_resp = api_request('https://api.mullvad.net/accounts/v1/devices', method='POST', data=device_data, token=token)
        
        ipv4 = dev_resp.get('ipv4_address')
        ipv6 = dev_resp.get('ipv6_address')
        
        if not ipv4:
            print("Failed to register device.")
            sys.exit(1)
            
        print(f"Device registered. Internal IP: {ipv4}")
        
        # Write Config
        config_filename = f"{selected_relay['hostname']}-{i}.conf"
        config_path = os.path.join(WG_CONFS_DIR, config_filename)
        
        endpoint_port = selected_relay.get('mullvad_port', 51820)
        
        # Ensure proper CIDR formatting (API usually includes it)
        if '/' not in ipv4: ipv4 += '/32'
        if '/' not in ipv6: ipv6 += '/128'

        wg_conf = f"""[Interface]
PrivateKey = {priv_key}
Address = {ipv4},{ipv6}
DNS = 1.1.1.1

[Peer]
PublicKey = {selected_relay['pubkey']}
Endpoint = {selected_relay['ipv4_addr_in']}:{endpoint_port}
AllowedIPs = 0.0.0.0/0,::/0
"""
        with open(config_path, "w") as f:
            f.write(wg_conf)
            
        generated_configs.append(config_path)
        print(f"Saved config to {config_path}")

    # Generate Docker Compose
    print("\nGenerating docker-compose.generated.yml...")
    services_yaml = ""
    base_port = 8000
    
    full_yaml = "version: '3.8'\n\nservices:"
    
    for i, conf_path in enumerate(generated_configs):
        basename = os.path.basename(conf_path)
        service_name = f"resolver-{os.path.splitext(basename)[0]}".replace("_", "-").replace(".", "-").lower()
        host_port = base_port + i
        
        services_yaml += f"""
  {service_name}:
    build: .
    container_name: {service_name}
    privileged: true
    sysctls:
      - net.ipv4.conf.all.src_valid_mark=1
    volumes:
      - ./{conf_path}:/etc/wireguard/wg0.conf
      - ./app:/app/app
      - ./uploads:/app/uploads
    ports:
      - "{host_port}:8000"
    environment:
      - PYTHONUNBUFFERED=1
    restart: unless-stopped
"""

    with open("docker-compose.generated.yml", "w") as f:
        f.write(full_yaml + services_yaml)
        
    print("\n=== Deployment Ready ===")
    print(f"Created {len(generated_configs)} configurations.")
    print("Run the following to start:")
    print("  docker compose -f docker-compose.generated.yml build")
    print("  docker compose -f docker-compose.generated.yml up -d")

if __name__ == "__main__":
    main()

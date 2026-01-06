import subprocess
import os

def process_massdns(input_file: str):
    """
    Runs massdns on the input file and generates .resolved and .unresolved output files.
    """
    resolved_file = f"{input_file}.resolved"
    unresolved_file = f"{input_file}.unresolved"
    resolver_list = "/app/resolver.txt"
    massdns_bin = "/usr/sbin/massdns"

    # Ensure binary exists
    if not os.path.exists(massdns_bin):
        raise FileNotFoundError(f"Massdns binary not found at {massdns_bin}")
    
    if not os.path.exists(resolver_list):
        raise FileNotFoundError(f"Resolver list not found at {resolver_list}")

    # Build command
    # /usr/sbin/massdns -q -t A -t MX -t NS -t CNAME --flush -c 5 -r resolver.txt input -o S -w resolved
    cmd = [
        massdns_bin,
        "-q",
        "-t", "A",
        "-t", "MX",
        "-t", "NS",
        "-t", "CNAME",
        "--flush",
        "-c", "5",
        "-r", resolver_list,
        input_file,
        "-o", "S",
        "-w", resolved_file
    ]

    print(f"Running command: {' '.join(cmd)}")
    
    # Run massdns
    # Capture stdout/stderr to avoid leaking logs if not needed, or redirect to a log file
    # User sample: 2>&1 >/dev/null
    with open(os.devnull, 'w') as devnull:
        subprocess.check_call(cmd, stdout=devnull, stderr=subprocess.STDOUT)

    # Post-process to find unresolved domains
    generate_unresolved(input_file, resolved_file, unresolved_file)

def generate_unresolved(input_file, resolved_file, unresolved_file):
    """
    Compares input domains with resolved domains to create the unresolved list.
    """
    resolved_domains = set()
    
    # Parse resolved file to get domains that had answers
    # Format (-o S): domain.com. A 1.2.3.4 (lines differ based on record type)
    # Usually the first column is the query name (fqdn with trailing dot)
    if os.path.exists(resolved_file):
        with open(resolved_file, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                parts = line.strip().split()
                if parts:
                    # Clean up trailing dot if present for comparison
                    domain = parts[0].rstrip('.')
                    resolved_domains.add(domain)

    # Read input file and write to unresolved if not in set
    with open(input_file, 'r', encoding='utf-8', errors='ignore') as infile, \
         open(unresolved_file, 'w', encoding='utf-8') as outfile:
        
        for line in infile:
            original_domain = line.strip()
            if not original_domain:
                continue
            
            # massdns expects FQDNs usually, input might not have them?
            # We compare loosely. If input is "google.com", massdns output starts with "google.com."
            # resolved_domains set stores "google.com" (trailing dot stripped)
            
            # Normalize input line for check
            check_domain = original_domain.rstrip('.')
            
            if check_domain not in resolved_domains:
                outfile.write(original_domain + "\n")

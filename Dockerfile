FROM python:3.10-slim-bullseye

# Install networking tools for Wireguard and debugging
RUN apt-get update && apt-get install -y \
    wireguard-tools \
    iptables \
    iproute2 \
    openresolv \
    curl \
    procps \
    dnsutils \
    traceroute \
    iputils-ping \
    && rm -rf /var/lib/apt/lists/*

# Setup Massdns
# Assuming the binary is already built and located in ./massdns/massdns on the host
COPY massdns/massdns /usr/sbin/massdns
RUN chmod +x /usr/sbin/massdns

WORKDIR /app

# Copy resolver list
COPY massdns/resolver.txt /app/resolver.txt

# Python setup
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Helper scripts
COPY check_connection.sh /app/check_connection.sh

# Entrypoint script
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

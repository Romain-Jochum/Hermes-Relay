# Connecting OpenWebUI to Hermes-Relay

This guide puts Hermes-Relay behind nginx on a domain whose DNS is managed by Cloudflare, then adds it to OpenWebUI as an OpenAI-compatible connection. The examples use `api.example.com`. Replace it with your own host name.

## Prerequisites

- Hermes-Relay running (the Docker Compose setup serves it on port 4000)
- OpenWebUI, on this server or another one
- nginx on the Hermes-Relay server
- a domain in a Cloudflare account

## Step 1: Configure Hermes-Relay

In `.env`:

```bash
# API Configuration
API_HOST=0.0.0.0  # Listen on all interfaces
API_PORT=4000
HERMES_API_KEY=<HERMES_API_KEY>
```

`HERMES_API_KEY` is the fallback key. You can also create keys stored in the database with `uv run app/cli/main.py create-api-key <name>`.

Check that the API answers:

```bash
curl http://localhost:4000/health
```

## Step 2: Configure the nginx reverse proxy

Create a site file:

```bash
sudo nano /etc/nginx/sites-available/hermes-relay
```

With this content:

```nginx
# HTTP to HTTPS redirect
server {
    listen 80;
    server_name api.example.com;  # Replace with your domain

    # Redirect all HTTP to HTTPS
    return 301 https://$server_name$request_uri;
}

# HTTPS server
server {
    listen 443 ssl http2;
    server_name api.example.com;  # Replace with your domain

    # SSL certificates (Cloudflare Origin Certificate)
    ssl_certificate /etc/ssl/certs/cloudflare-origin.crt;
    ssl_certificate_key /etc/ssl/private/cloudflare-origin.key;

    # SSL configuration
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;

    # Logging
    access_log /var/log/nginx/hermes-relay-access.log;
    error_log /var/log/nginx/hermes-relay-error.log;

    # Long timeouts: loading a model can take several minutes
    proxy_connect_timeout 600s;
    proxy_send_timeout 600s;
    proxy_read_timeout 600s;
    send_timeout 600s;

    # Increase body size for large requests/responses
    client_max_body_size 100M;

    # Proxy settings
    location / {
        proxy_pass http://127.0.0.1:4000;
        proxy_http_version 1.1;

        # Headers
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Forwarded-Port $server_port;

        # WebSocket headers (not used: the relay streams with server-sent events)
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        # Buffering (disable for streaming)
        proxy_buffering off;
        proxy_cache off;
    }

    # Health check endpoint (optional, for monitoring)
    location /health {
        proxy_pass http://127.0.0.1:4000/health;
        access_log off;
    }
}
```

With `proxy_buffering off`, streamed tokens reach the client as vLLM produces them. The relay also sends `X-Accel-Buffering: no` on streamed responses.

Enable the site:

```bash
# Create symbolic link
sudo ln -s /etc/nginx/sites-available/hermes-relay /etc/nginx/sites-enabled/

# Test configuration
sudo nginx -t

# Reload nginx
sudo systemctl reload nginx
```

## Step 3: Configure Cloudflare

### DNS record

In the Cloudflare dashboard, open your domain, go to DNS, then Records, and add a record with these settings:

- type `A`
- name `api`, or another subdomain
- your server's public IPv4 address
- proxy status on (orange cloud), so traffic goes through Cloudflare
- TTL left on Auto

### TLS mode and origin certificate

Under SSL/TLS, set the encryption mode to Full (strict). In that mode Cloudflare only accepts a certificate it trusts on nginx. The configuration above expects a Cloudflare Origin Certificate:

1. Go to SSL/TLS, then Origin Server, and click Create Certificate.
2. Enter the host name (`api.example.com`, or `*.example.com` for a wildcard) and keep the default validity of 15 years.
3. Copy the certificate and the private key to the server:

```bash
# Save certificate
sudo nano /etc/ssl/certs/cloudflare-origin.crt
# Paste the certificate content

# Save private key
sudo nano /etc/ssl/private/cloudflare-origin.key
# Paste the private key content

# Set proper permissions
sudo chmod 600 /etc/ssl/private/cloudflare-origin.key
sudo chmod 644 /etc/ssl/certs/cloudflare-origin.crt
```

Cloudflare's proxy returns error 524 when the origin sends no response within its proxy read timeout, 125 seconds by default. The relay sends nothing until the model is loaded, so a request that triggers a model load through the proxy can end with a 524 even though nginx would wait 600 seconds. The load itself continues on the server.

## Step 4: Check the endpoints through the proxy

OpenWebUI needs `/v1/models`:

```bash
curl https://api.example.com/v1/models \
  -H "Authorization: Bearer $HERMES_API_KEY"
```

Expected response (`created` is the time of the request):

```json
{
  "object": "list",
  "data": [
    {
      "id": "ministral-3-8b",
      "object": "model",
      "created": 1234567890,
      "owned_by": "hermes-relay"
    },
    {
      "id": "rnj-1-instruct",
      "object": "model",
      "created": 1234567890,
      "owned_by": "hermes-relay"
    }
  ]
}
```

Then a chat completion:

```bash
curl https://api.example.com/v1/chat/completions \
  -H "Authorization: Bearer $HERMES_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "ministral-3-8b",
    "messages": [{"role": "user", "content": "Hello"}],
    "max_tokens": 50
  }'
```

## Step 5: Add the connection in OpenWebUI

1. As an administrator, open Settings, then Admin, then Connections, and find the list of OpenAI API connections.
2. Add a connection. OpenAI is the right provider type for any OpenAI-compatible server.
3. Set the URL to your domain followed by `/v1`, without `/models` or `/chat/completions`. OpenWebUI appends those paths itself.
4. Set the API key to `HERMES_API_KEY` or to a key created with the CLI.
5. Leave the model list empty so OpenWebUI reads both models from `/v1/models`, or enter `ministral-3-8b` or `rnj-1-instruct` to limit it.
6. Save, then send a test message.

The URL for the setup in this guide:

```text
https://api.example.com/v1
```

One connection is enough for both models. Choosing the other model in a chat makes the relay swap models on the GPU, which takes several minutes (see [Known issues](#known-issues)).

| Name in OpenWebUI | Model loaded by vLLM |
|---|---|
| `ministral-3-8b` | `mistralai/Ministral-3-8B-Instruct-2512` |
| `rnj-1-instruct` | `Doradus/RnJ-1-Instruct-FP8` |

## Step 6: Security

### Firewall

```bash
# Allow HTTP and HTTPS
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp

# Verify firewall status
sudo ufw status
```

Docker publishes port 4000 on every interface, and its iptables rules bypass ufw. To reach the relay only through nginx, change the port mapping in `docker/docker-compose.yml` to `127.0.0.1:4000:4000`.

### Rate limiting (optional)

The relay has no rate limiting of its own. nginx can add one:

```nginx
# In the http context: at the top of the site file, outside any server block
limit_req_zone $binary_remote_addr zone=hermes_limit:10m rate=10r/s;

# Inside the HTTPS server block
location / {
    limit_req zone=hermes_limit burst=20 nodelay;
    # ... rest of proxy configuration
}
```

Behind the Cloudflare proxy, `$binary_remote_addr` is a Cloudflare address, so this limits each Cloudflare edge address rather than each client. Restoring the client address takes the `real_ip_header CF-Connecting-IP` directive and a `set_real_ip_from` line for each Cloudflare range.

### API keys

- Never commit a key to version control.
- Use long random keys. `create-api-key` generates one and stores only its SHA-256 hash.
- The CLI cannot revoke a key. To disable one, set `is_active` to false in the `api_keys` table.
- Cloudflare Access can add a second authentication layer in front of the relay.

### IP restrictions (optional)

To accept connections from Cloudflare only, list its ranges in the server block. Take the current list from [Cloudflare's published IP ranges](https://www.cloudflare.com/ips/).

```nginx
# Allow only Cloudflare IPs (update this list from Cloudflare)
allow 173.245.48.0/20;
allow 103.21.244.0/22;
# ... add more Cloudflare IP ranges
deny all;
```

## Step 7: Troubleshooting

### 404 on /v1/models

The URL in OpenWebUI must end with `/v1`, not `/v1/models`. Compare a direct request with one through nginx:

```bash
# Test endpoint directly
curl https://api.example.com/v1/models \
  -H "Authorization: Bearer $HERMES_API_KEY"

# Check nginx logs
sudo tail -f /var/log/nginx/hermes-relay-access.log

# Verify endpoint is registered
curl http://localhost:4000/v1/models \
  -H "Authorization: Bearer $HERMES_API_KEY"
```

### 502 Bad Gateway

nginx cannot reach the relay: the container is down, or the port in `proxy_pass` is wrong.

```bash
# Check if API is running
sudo docker ps | grep hermes-api

# Check nginx error logs
sudo tail -f /var/log/nginx/hermes-relay-error.log

# Test local connection
curl http://127.0.0.1:4000/health
```

### Certificate errors

The certificate must sit at the paths nginx expects and must not have expired.

```bash
# Verify certificate
sudo openssl x509 -in /etc/ssl/certs/cloudflare-origin.crt -text -noout

# Check nginx SSL configuration
sudo nginx -t
```

### Timeouts

A timeout on the first request to a model usually means the model was still loading. nginx waits 600 seconds and the relay waits `ENGINE_STARTUP_TIMEOUT` (300 seconds by default) for vLLM, but the Cloudflare proxy gives up after 125 seconds. There is no preloading. To load a model before using OpenWebUI, send it one request with `curl` and wait for the answer.

### OpenWebUI cannot connect

- The URL must end with `/v1`.
- The key must match `HERMES_API_KEY` or a key created with the CLI.
- CORS only matters when a browser calls the relay directly. The relay allows every origin unless `API_CORS_ORIGINS` says otherwise.

## Step 8: Monitoring

```bash
# nginx access and error logs
sudo tail -f /var/log/nginx/hermes-relay-access.log
sudo tail -f /var/log/nginx/hermes-relay-error.log

# Hermes-Relay logs
sudo docker logs hermes-api -f

# Filter for chat requests
sudo docker logs hermes-api | grep "chat/completions"

# Watch GPU usage
watch -n 1 nvidia-smi
```

## Serving under a path

To serve the relay under a path such as `/api` on your main domain, strip that prefix before passing the request on. The trailing slashes do that: nginx replaces `/api/` with `/`.

```nginx
location /api/ {
    proxy_pass http://127.0.0.1:4000/;
    # ... rest of proxy configuration
}
```

The OpenWebUI URL then becomes:

```text
https://example.com/api/v1
```

## Known issues

### First answer after a model load not shown

The first request that loads a model, at startup or after a switch, never shows its answer in OpenWebUI. Loading takes 2–5 minutes (weights into GPU memory, KV cache, compilation), and the relay sends nothing, streamed or not, until the model is ready. A timeout on the OpenWebUI side is the likely cause, not confirmed. Behind the Cloudflare proxy, the 125-second limit described in step 3 also applies.

The request still completes on the server, and later requests display normally.

### Slow model switches

Switching between the two models took more than 5 minutes in my tests. The relay stops the running vLLM process, and the new one loads its weights, allocates its KV cache and compiles. Nothing is preloaded, so group your work by model to avoid switches.

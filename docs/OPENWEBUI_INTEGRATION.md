# OpenWebUI Integration Guide

This guide explains how to connect OpenWebUI to Hermes Relay, exposing it via nginx reverse proxy and Cloudflare DNS.

## Prerequisites

- Hermes Relay API running and accessible
- OpenWebUI installed (remote server)
- nginx installed on the server
- Cloudflare account with DNS management
- Domain name configured in Cloudflare

## Step 1: Configure Hermes Relay for External Access

### 1.1 Update Environment Variables

Ensure your `.env` file has the API configured to accept external connections:

```bash
# API Configuration
API_HOST=0.0.0.0  # Listen on all interfaces
API_PORT=4000
HERMES_API_KEY=your-secret-api-key-here
```

### 1.2 Verify API is Accessible

Test that the API responds:

```bash
curl http://localhost:4000/health
```

## Step 2: Configure nginx Reverse Proxy

### 2.1 Create nginx Configuration

Create a new nginx configuration file for your domain:

```bash
sudo nano /etc/nginx/sites-available/hermes-relay
```

Add the following configuration:

```nginx
# HTTP to HTTPS redirect
server {
    listen 80;
    server_name api.yourdomain.com;  # Replace with your domain

    # Redirect all HTTP to HTTPS
    return 301 https://$server_name$request_uri;
}

# HTTPS server
server {
    listen 443 ssl http2;
    server_name api.yourdomain.com;  # Replace with your domain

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

    # Increase timeouts for long-running requests (model inference can take time)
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
        
        # WebSocket support (if needed for streaming)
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

### 2.2 Enable the Configuration

```bash
# Create symbolic link
sudo ln -s /etc/nginx/sites-available/hermes-relay /etc/nginx/sites-enabled/

# Test configuration
sudo nginx -t

# Reload nginx
sudo systemctl reload nginx
```

## Step 3: Configure Cloudflare DNS

### 3.1 Add DNS Record

1. Log in to your Cloudflare dashboard
2. Select your domain
3. Go to **DNS** → **Records**
4. Click **Add record**
5. Configure:
   - **Type**: A
   - **Name**: `api` (or your preferred subdomain)
   - **IPv4 address**: Your server's public IP address
   - **Proxy status**: Enabled (orange cloud) - This routes traffic through Cloudflare
   - **TTL**: Auto

### 3.2 Configure SSL/TLS

1. Go to **SSL/TLS** in Cloudflare dashboard
2. Set **SSL/TLS encryption mode** to **Full (strict)**
3. This ensures end-to-end encryption

### 3.3 Create Origin Certificate (Optional but Recommended)

For better security, use Cloudflare Origin Certificate:

1. Go to **SSL/TLS** → **Origin Server**
2. Click **Create Certificate**
3. Configure:
   - **Hostnames**: `api.yourdomain.com` (or `*.yourdomain.com` for wildcard)
   - **Validity**: 15 years (default)
4. Copy the **Origin Certificate** and **Private Key**
5. Save them on your server:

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

Update the nginx configuration to use these certificates (as shown in Step 2.1).

## Step 4: Verify API Endpoints

### 4.1 Test /v1/models Endpoint

Before configuring OpenWebUI, verify that the `/v1/models` endpoint is accessible:

```bash
curl https://api.yourdomain.com/v1/models \
  -H "Authorization: Bearer YOUR_API_KEY"
```

Expected response:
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

### 4.2 Test /v1/chat/completions Endpoint

Verify chat completions work:

```bash
curl https://api.yourdomain.com/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "ministral-3-8b",
    "messages": [{"role": "user", "content": "Hello"}],
    "max_tokens": 50
  }'
```

## Step 5: Configure OpenWebUI

### 5.1 Add Custom OpenAI-Compatible Endpoint

1. Open OpenWebUI in your browser
2. Go to **Settings** → **Connections** (or **Models**)
3. Click **Add Connection** or **Add Model**
4. Select **OpenAI** or **Custom OpenAI API**

### 5.2 Configure Connection

Fill in the connection details:

- **Name**: `Hermes Relay` (or any name you prefer)
- **API Base URL**: `https://api.yourdomain.com/v1` (your nginx-proxied endpoint)
  - **Important**: Include the `/v1` prefix, but NOT `/v1/models` or `/v1/chat/completions`
  - OpenWebUI will automatically append the endpoint paths
- **API Key**: Your `HERMES_API_KEY` from Hermes Relay `.env` file
- **Model**: Leave empty (OpenWebUI will fetch available models from `/v1/models`) or specify `ministral-3-8b` or `rnj-1-instruct`

### 5.3 Test Connection

1. Save the connection
2. OpenWebUI should automatically fetch available models from `/v1/models`
3. Try sending a test message
4. Check OpenWebUI logs if there are issues

## Step 6: Security Considerations

### 6.1 Firewall Configuration

Ensure your firewall allows traffic:

```bash
# Allow HTTP and HTTPS
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp

# Verify firewall status
sudo ufw status
```

### 6.2 Rate Limiting (Optional)

Add rate limiting to nginx to prevent abuse:

```nginx
# Add to nginx configuration, inside the server block
limit_req_zone $binary_remote_addr zone=hermes_limit:10m rate=10r/s;

location / {
    limit_req zone=hermes_limit burst=20 nodelay;
    # ... rest of proxy configuration
}
```

### 6.3 API Key Security

- **Never** commit API keys to version control
- Use strong, randomly generated API keys
- Rotate API keys periodically
- Consider using Cloudflare Access for additional authentication layer

### 6.4 IP Restrictions (Optional)

If you want to restrict access to specific IPs (e.g., Cloudflare IPs only):

```nginx
# Allow only Cloudflare IPs (update this list from Cloudflare)
allow 173.245.48.0/20;
allow 103.21.244.0/22;
# ... add more Cloudflare IP ranges
deny all;
```

## Step 7: Testing

### 7.1 Test API Endpoints

```bash
# Test via HTTPS
curl https://api.yourdomain.com/health

# Test with API key
curl https://api.yourdomain.com/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "ministral-3-8b",
    "messages": [{"role": "user", "content": "Hello"}],
    "max_tokens": 50
  }'
```

### 7.2 Test from OpenWebUI

1. Send a test message in OpenWebUI
2. Check nginx logs: `sudo tail -f /var/log/nginx/hermes-relay-access.log`
3. Check Hermes Relay logs: `sudo docker logs hermes-api -f`

## Step 8: Troubleshooting

### Issue: /v1/models Not Found (404)

**Causes:**
- Endpoint not registered correctly
- Wrong API Base URL in OpenWebUI
- nginx routing issue

**Solutions:**
```bash
# Test endpoint directly
curl https://api.yourdomain.com/v1/models \
  -H "Authorization: Bearer YOUR_API_KEY"

# Check nginx logs
sudo tail -f /var/log/nginx/hermes-relay-access.log

# Verify endpoint is registered
curl http://localhost:4000/v1/models \
  -H "Authorization: Bearer YOUR_API_KEY"
```

**Note**: Make sure OpenWebUI API Base URL is `https://api.yourdomain.com/v1` (with `/v1` prefix), not `https://api.yourdomain.com/v1/models`.

### Issue: 502 Bad Gateway

**Causes:**
- Hermes Relay API not running
- Wrong port in nginx configuration
- Firewall blocking connection

**Solutions:**
```bash
# Check if API is running
sudo docker ps | grep hermes-api

# Check nginx error logs
sudo tail -f /var/log/nginx/hermes-relay-error.log

# Test local connection
curl http://127.0.0.1:4000/health
```

### Issue: SSL Certificate Errors

**Causes:**
- Certificate not properly installed
- Wrong certificate paths in nginx config
- Certificate expired

**Solutions:**
```bash
# Verify certificate
sudo openssl x509 -in /etc/ssl/certs/cloudflare-origin.crt -text -noout

# Check nginx SSL configuration
sudo nginx -t
```

### Issue: Timeout Errors

**Causes:**
- Model startup takes too long (first request - see Known Issues section below)
- Inference takes longer than timeout

**Solutions:**
- Increase nginx timeouts (already configured in Step 2.1)
- Increase `ENGINE_STARTUP_TIMEOUT` in Hermes Relay `.env`
- Consider pre-warming models (future feature)

### Issue: OpenWebUI Can't Connect

**Causes:**
- Wrong API Base URL
- API key incorrect
- CORS issues

**Solutions:**
- Verify API Base URL format: `https://api.yourdomain.com/v1` (note the `/v1`)
- Check API key matches `HERMES_API_KEY` in `.env`
- Verify CORS settings in Hermes Relay (should allow all origins by default)

## Step 9: Available Models

After configuration, OpenWebUI can use these models:

- **ministral-3-8b**: Ministral-3-8B-Instruct-2512 (FP8)
- **rnj-1-instruct**: RnJ-1-Instruct-FP8

To use a specific model in OpenWebUI, specify it in the model field when creating a chat or in the connection settings.

## Step 10: Monitoring

### 10.1 Check nginx Logs

```bash
# Access logs
sudo tail -f /var/log/nginx/hermes-relay-access.log

# Error logs
sudo tail -f /var/log/nginx/hermes-relay-error.log
```

### 10.2 Check Hermes Relay Logs

```bash
# API logs
sudo docker logs hermes-api -f

# Filter for specific requests
sudo docker logs hermes-api | grep "chat/completions"
```

### 10.3 Monitor GPU Usage

```bash
# Watch GPU usage
watch -n 1 nvidia-smi
```

## Additional Configuration

### Custom Domain Path (Optional)

If you want to serve Hermes Relay at a path (e.g., `https://yourdomain.com/api`):

```nginx
location /api {
    proxy_pass http://127.0.0.1:4000;
    # ... rest of proxy configuration
}
```

Then configure OpenWebUI with: `https://yourdomain.com/api/v1`

### Multiple Models in OpenWebUI

You can create separate connections in OpenWebUI for each model:

1. **Connection 1**: `ministral-3-8b`
   - API Base URL: `https://api.yourdomain.com/v1`
   - Model: `ministral-3-8b`

2. **Connection 2**: `rnj-1-instruct`
   - API Base URL: `https://api.yourdomain.com/v1`
   - Model: `rnj-1-instruct`

This allows you to easily switch between models in OpenWebUI.

## Summary

After completing these steps:

1. ✅ Hermes Relay API is accessible via `https://api.yourdomain.com`
2. ✅ nginx handles SSL termination and reverse proxying
3. ✅ Cloudflare provides DNS, DDoS protection, and CDN
4. ✅ OpenWebUI can connect and use both models
5. ✅ All traffic is encrypted end-to-end

Your setup is now production-ready for external access!

## Known Issues & Limitations

### First Request Not Displayed in OpenWebUI

**Issue**: The first request (when changing model or just loading vLLM) is never displayed in OpenWebUI.

**Cause**: 
- Model loading takes 2-5 minutes (loading model into GPU memory, initializing KV cache)
- OpenWebUI may timeout before the response starts streaming
- The streaming response doesn't begin until the model is fully loaded

**Workaround**: 
- Wait for the first request to complete (even if not visible in UI)
- Subsequent requests will work normally and display correctly in real-time
- Consider pre-loading models before switching (future enhancement)

**Status**: Under investigation - this is a known limitation of the current MVP implementation.

### Model Switching Performance

**Issue**: Switching between models (e.g., Ministral to RnJ) takes 5+ minutes.

**Cause**: 
- Current model must be fully unloaded
- New model must be loaded into GPU memory
- KV cache initialization and model compilation

**Status**: Known limitation - optimization planned for future versions.

**Workaround**: 
- Plan model usage to minimize switches
- Use external models during model switching time (future enhancement: pre-loading)


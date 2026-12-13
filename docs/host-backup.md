# Access host backup gateway

`APP_MODE=host_backup_gateway` uses Render only as a password-protected HTTPS relay. It does not open a database or run Calendar workers. Existing backend modes remain available.

Required environment: `BACKEND_TOKEN` (at least 32 characters), `PUBLIC_URL` (the fixed HTTPS origin), `HOST=0.0.0.0`. Run the existing `python app.py` command. Do not commit real tokens, Google credentials, Access files or connection passwords.

The owner controller starts the local backend in opt-in remote mode, creates a Cloudflare Quick Tunnel, and registers it every 30 seconds at `POST /__host/register` using `X-Backend-Token`. The gateway accepts only HTTPS `*.trycloudflare.com` origins and validates a protected backend health response before accepting them. Registration expires after 150 seconds and lives only in process memory; after a gateway restart the controller registers again automatically. No Render API key or persistent Render disk is needed. Quick Tunnels are temporary testing infrastructure without an uptime guarantee.

Browser access uses HTTP Basic authentication over HTTPS, username `studytrack`. The password is the first 24 hex characters of HMAC-SHA256(BACKEND_TOKEN, `studytrack-backup-browser-v1`); only the owner controller writes it into a private connection file. The browser password cannot be used as the backend or registration token. The gateway removes browser Authorization headers and replaces any submitted backend token before forwarding. Two Set-Cookie headers, CSRF, Origin and If-Match are preserved. Both local account and OAuth cookies must be Secure in remote mode. Google callbacks use PUBLIC_URL; normal local mode continues to use localhost.

Keep the home PC awake and online. Only one backend should run against the same Access file. A school browser needs no Python or Access driver. Access files on other computers are separate copies and are not automatically merged.

`GET /__host/health` checks only the gateway, so a temporarily offline PC does not cause Render restart loops. All website, asset, data and OAuth paths require the browser password. Direct access to the tunnel requires the separate backend secret. The controller and Windows Job Object stop the backend and tunnel together.

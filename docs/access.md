# Private access from a phone

Rayan Ali · Hamzah Ali

Keep the default loopback configuration for use on the Mac. For a phone, install and sign in to Tailscale on both devices. Enable tailnet HTTPS in your own network and restrict access to the intended owner. You need an active login session on the awake Mac. No public Funnel or router forwarding is required.

Use the Mac's full tailnet DNS name without a trailing dot and your exact Tailscale login. Stop your previous Parallel process before starting the persistent instance with these variables.

```sh
PARALLEL_HOST='your-mac.example.ts.net' PARALLEL_OWNER='your-login@example.com' .venv/bin/python server.py
```

In a second terminal, review existing routes with `tailscale serve status`. Use a dedicated host with no conflicting route. Start foreground Serve and keep it running.

```sh
tailscale serve http://127.0.0.1:7388
```

Open the HTTPS URL printed by Serve on the phone. Test with the fictional conversation first. Verify that another tailnet user cannot load the app. Stop the foreground Serve process with Control-C when finished.

Parallel requires the configured Host and the owner's Tailscale-User-Login identity header on remote requests. This relies on the trusted proxy supplying the header. Never put another reverse proxy on this port or use public forwarding. Local processes on this Mac are trusted. Loopback requests and the selected owner receive a short-lived browser session cookie valid until server restart or browser-session expiry. Browser writes require an exact origin match.

See [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) and [command reference](https://tailscale.com/docs/reference/tailscale-cli/serve).

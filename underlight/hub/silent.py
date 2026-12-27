"""How a browser is started that nobody sees."""
from __future__ import annotations


def quiet(*heard: str) -> tuple[str, ...]:
    """For every start of the browser that nobody sees: it speaks to nobody but the hosts in `heard`.

    The proxy address has nothing listening behind it, so traffic that request interception cannot see (WebSocket, telemetry, popups) dies there as well.
    """
    return (
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--disable-sync",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-default-apps",
        "--disable-breakpad",
        "--disable-crash-reporter",
        "--metrics-recording-only",
        "--mute-audio",
        "--hide-scrollbars",
        "--proxy-server=http://127.0.0.1:9",
        f"--proxy-bypass-list={';'.join(('<-loopback>', *heard))}",
        f"--host-resolver-rules={', '.join(('MAP * ~NOTFOUND', *(f'EXCLUDE {host}' for host in heard)))}",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    )

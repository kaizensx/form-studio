"""Outgoing HTTPS for the engine: one SSL context and one proxy rule that work inside the packaged app and on company
networks.

Certificates. The packaged app has no system Python, so OpenSSL's default certificate folder does not exist and an
https request fails with CERTIFICATE_VERIFY_FAILED unless something else is trusted. In order:

    1. the operating system's own trust store, through truststore (MIT) when it is installed: the macOS keychain, the
       Windows certificate store, the Linux system bundle. A company CA that IT installed on the computer is trusted
       this way, so a network that inspects HTTPS ("TLS interception") works without anything to set;
    2. certifi's CA bundle, shipped with the app, in addition (never instead);
    3. a CA file the person names: [network] ca_file in studio.toml (Settings › Setup & Updates › Network), or the
       environment variables FORM_CA_FILE, SSL_CERT_FILE or REQUESTS_CA_BUNDLE.

    Without truststore (a source install that lacks it) the fallback is OpenSSL's default paths plus certifi plus the
    named file; on Windows that misses a CA installed only in the certificate store, so the message below says to
    name the file instead.

Proxies. [network] proxy (and [network] no_proxy) when set; otherwise HTTPS_PROXY / HTTP_PROXY / NO_PROXY (either
case); otherwise the system's proxy settings (macOS System Settings, the Windows internet options), as urllib reads
them. A host in no_proxy goes direct. Loopback addresses always go direct.

When a certificate cannot be checked, tls_message() says what that usually means: the network replaces HTTPS
certificates, and the company CA has to be added.
"""
from __future__ import annotations

import os
import ssl
import urllib.error
import urllib.request
from pathlib import Path

_CTX: ssl.SSLContext | None = None
_CTX_KEY: tuple | None = None
CA_ENV = ("FORM_CA_FILE", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE")
TLS_HINT = ("Your network replaces HTTPS certificates (common on company networks). Add your company's CA certificate "
            "in Settings › Setup & Updates › Network, then try again.")


def _cfg() -> dict:
    try:
        from . import config
        return config.load()
    except Exception:                                    # noqa: BLE001 (no studio.toml yet: defaults)
        return {}


def _network(cfg: dict | None) -> dict:
    return dict(((cfg if cfg is not None else _cfg()) or {}).get("network") or {})


def ca_file() -> str | None:
    try:
        import certifi
        path = certifi.where()
        return path if os.path.isfile(path) else None
    except Exception:
        return None


def custom_ca(cfg: dict | None = None) -> str | None:
    """The CA file the person named (Settings, then the environment), or None. A name that is not a file is ignored
    here and reported by describe()."""
    cands = [str(_network(cfg).get("ca_file") or "").strip()] + [os.environ.get(k, "").strip() for k in CA_ENV]
    for c in cands:
        if c and Path(c).expanduser().is_file():
            return str(Path(c).expanduser())
    return None


def truststore_available() -> bool:
    try:
        import truststore  # noqa: F401
        return True
    except Exception:                                    # noqa: BLE001
        return False


def _make(custom: str | None) -> tuple[ssl.SSLContext, str]:
    ctx, store = None, "openssl"
    try:
        import truststore
        ctx, store = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT), "system"
    except Exception:                                    # noqa: BLE001
        ctx = ssl.create_default_context()
    ca = ca_file()
    if ca:
        ctx.load_verify_locations(cafile=ca)            # in addition to the system store, never instead of it
    if custom:
        ctx.load_verify_locations(cafile=custom)
    return ctx, store


def ssl_context(cfg: dict | None = None) -> ssl.SSLContext:
    global _CTX, _CTX_KEY
    custom = custom_ca(cfg)
    key = (custom, os.path.getmtime(custom) if custom else 0)
    if _CTX is None or _CTX_KEY != key:
        _CTX, _ = _make(custom)
        _CTX_KEY = key
    return _CTX


def reset() -> None:
    """Forget the context (after the CA setting changed)."""
    global _CTX, _CTX_KEY
    _CTX = _CTX_KEY = None


# ---- proxies ------------------------------------------------------------------------------------------------------

def _env(*names: str) -> str:
    for n in names:
        for k in (n, n.lower()):
            v = os.environ.get(k, "").strip()
            if v:
                return v
    return ""


def proxies(cfg: dict | None = None) -> dict:
    """{"https": url, "http": url, "no_proxy": "a,b", "source": "settings" | "environment" | "system" | "none"}."""
    net = _network(cfg)
    p = str(net.get("proxy") or "").strip()
    if p:
        return {"https": p, "http": p, "no_proxy": str(net.get("no_proxy") or "").strip(), "source": "settings"}
    hs, h = _env("HTTPS_PROXY"), _env("HTTP_PROXY")
    if hs or h:
        return {"https": hs or h, "http": h or hs, "no_proxy": _env("NO_PROXY"), "source": "environment"}
    try:
        sysp = urllib.request.getproxies()              # macOS SystemConfiguration, the Windows registry
    except Exception:                                    # noqa: BLE001
        sysp = {}
    if sysp.get("https") or sysp.get("http"):
        return {"https": sysp.get("https") or sysp.get("http"), "http": sysp.get("http") or sysp.get("https"),
                "no_proxy": sysp.get("no", ""), "source": "system"}
    return {"https": "", "http": "", "no_proxy": "", "source": "none"}


def bypass(host: str, no_proxy: str) -> bool:
    """Does `host` go direct? Loopback always; else a no_proxy entry matches it (`*`, a name, `.suffix`, a suffix)."""
    h = (host or "").split(":")[0].strip("[]").lower()
    if h in ("localhost", "127.0.0.1", "::1") or h.endswith(".localhost"):
        return True
    for e in (x.strip().lower() for x in (no_proxy or "").replace(";", ",").split(",")):
        if not e:
            continue
        if e == "*":
            return True
        e = e.split(":")[0].lstrip("*")
        if h == e.lstrip(".") or h.endswith(e if e.startswith(".") else "." + e):
            return True
    return False


def opener(url: str, cfg: dict | None = None, context: ssl.SSLContext | None = None):
    """A urllib opener for `url`: the proxy rule above and, for https, the SSL context."""
    import urllib.parse
    host = urllib.parse.urlsplit(url).netloc
    px = proxies(cfg)
    handlers = []
    if px["source"] == "none" or bypass(host, px["no_proxy"]):
        handlers.append(urllib.request.ProxyHandler({}))
    else:
        handlers.append(urllib.request.ProxyHandler({k: px[k] for k in ("https", "http") if px[k]}))
    if url.startswith("https://"):
        handlers.append(urllib.request.HTTPSHandler(context=context or ssl_context(cfg)))
    return urllib.request.build_opener(*handlers)


def urlopen(req, timeout: float = 30, cfg: dict | None = None):
    """urllib.request.urlopen with certificates that work in the packaged app and the proxy rule. Loopback URLs need
    no context and never use a proxy."""
    url = req.full_url if isinstance(req, urllib.request.Request) else str(req)
    if url.startswith("https://"):
        if _plain_env(cfg):                                 # nothing configured: the plain call (kept for tests that patch it)
            return urllib.request.urlopen(req, timeout=timeout, context=ssl_context(cfg))
        return opener(url, cfg).open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)


def _plain_env(cfg: dict | None = None) -> bool:
    """No proxy from settings or the environment: urllib's own handling (which reads the system proxy) is the same."""
    return not str(_network(cfg).get("proxy") or "").strip() and not _env("HTTPS_PROXY", "HTTP_PROXY")


# ---- explaining failures ------------------------------------------------------------------------------------------

def is_tls_failure(e: BaseException) -> bool:
    r = getattr(e, "reason", e)
    s = str(r).upper()
    return isinstance(r, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in s or \
        "SELF SIGNED CERTIFICATE" in s or "UNABLE TO GET LOCAL ISSUER" in s


def tls_message(host: str) -> str:
    return f"The secure connection to {host} could not be checked. {TLS_HINT}"


def plain_error(e: BaseException, host: str) -> str:
    """Why a request failed, in words a person reads: never the OS's "[Errno 8] nodename nor servname provided"."""
    import socket
    r = getattr(e, "reason", e)
    if isinstance(r, socket.gaierror) or "nodename nor servname" in str(r) or "Name or service not known" in str(r):
        return f"Form Studio could not find {host}. Check the address, and that this computer is online."
    if isinstance(r, (TimeoutError, socket.timeout)) or "timed out" in str(r):
        return f"{host} did not answer in time."
    if isinstance(r, ConnectionRefusedError):
        return f"{host} refused the connection."
    if is_tls_failure(e):
        return tls_message(host)
    if isinstance(r, ssl.SSLError) or "CERTIFICATE" in str(r).upper():
        return f"The secure connection to {host} could not be checked."
    if "407" in str(r) or "Proxy Authentication" in str(r):
        return f"The proxy asked for a sign-in to reach {host}. Put the user name in the proxy address (Settings › Setup & Updates › Network)."
    if isinstance(r, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
        return f"The connection to {host} was cut off."
    return f"Could not reach {host}."


def describe(cfg: dict | None = None) -> dict:
    """What Settings shows: the proxy in use and where it came from, which certificates are trusted, and problems."""
    net = _network(cfg)
    px = proxies(cfg)
    named = str(net.get("ca_file") or "").strip()
    custom = custom_ca(cfg)
    problems = []
    if named and not Path(named).expanduser().is_file():
        problems.append(f"The CA file {named} is not there.")
    ts = truststore_available()
    return {"proxy": {"url": _redact(px["https"] or px["http"]), "source": px["source"], "no_proxy": px["no_proxy"]},
            "trust": {"system": ts, "certifi": bool(ca_file()), "custom": custom or "",
                      "text": ("the system's trust store" if ts else "OpenSSL's certificates") +
                              (" and Form Studio's bundle" if ca_file() else "") + (f", plus {Path(custom).name}" if custom else "")},
            "fallback": "" if ts else ("A CA installed only in the system's certificate store is not seen here; name "
                                       "its file under Network instead."),
            "problems": problems}


def _redact(url: str) -> str:
    """A proxy address without its password."""
    import urllib.parse
    if not url:
        return ""
    try:
        u = urllib.parse.urlsplit(url)
        if u.password:
            netloc = f"{u.username}:***@{u.hostname}" + (f":{u.port}" if u.port else "")
            return urllib.parse.urlunsplit((u.scheme, netloc, u.path, u.query, u.fragment))
    except ValueError:
        pass
    return url


def test(url: str = "https://github.com", cfg: dict | None = None, timeout: float = 8) -> dict:
    """One HEAD request on the person's click: {"ok", "message"}."""
    import urllib.parse
    host = urllib.parse.urlsplit(url).netloc
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "form-studio"})
        with opener(url, cfg).open(req, timeout=timeout) as r:
            return {"ok": True, "status": getattr(r, "status", 200), "message": f"Reached {host}."}
    except urllib.error.HTTPError as e:                  # an answer is a connection that works
        return {"ok": True, "status": e.code, "message": f"Reached {host} (it answered {e.code})."}
    except Exception as e:                               # noqa: BLE001
        return {"ok": False, "tls": is_tls_failure(e), "message": plain_error(e, host)}

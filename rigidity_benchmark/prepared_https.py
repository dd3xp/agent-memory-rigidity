"""Open strict TLS before logging an HTTP intent. One intent can send at most once."""
from http.client import HTTPSConnection, HTTPException
import ssl
from urllib.parse import urlsplit

from .durable_native import InfrastructurePause


class PreparedHTTPS:
    """Prepare only the registered origin, without a request body or authentication."""

    def __init__(self, origin, sleep, factory=HTTPSConnection):
        u = urlsplit(origin)
        if (u.scheme != "https" or not u.hostname or u.username is not None or
                u.password is not None or u.query or u.fragment):
            raise ValueError("Bad origin")
        self.url = u
        self.sleep = sleep
        self.factory = factory
        self.connection = None
        self.failed_connects = 0

    def connect(self):
        if self.connection is not None:
            raise InfrastructurePause("Unused connection")
        context = ssl.create_default_context()
        for wait in (0, 2, 5, 15, 30, 60, 120):
            if wait:
                self.sleep(wait)
            c = self.factory(self.url.hostname, self.url.port, context=context, timeout=30)
            try:
                c.connect()
                c.sock.settimeout(900)
                # Even a closed socket cannot cause an implicit reconnect after the intent.
                c.auto_open = False
                self.connection = c
                return
            except ssl.SSLCertVerificationError:
                c.close()
                raise
            except OSError:
                c.close()
                self.failed_connects += 1
        raise InfrastructurePause("No verified connection. No HTTP send attempted.")

    def __call__(self, url, body, key, kind):
        u = urlsplit(url)
        c, self.connection = self.connection, None
        if c is None:
            raise InfrastructurePause("No prepared connection")
        status, headers, chunks, failure = None, {}, [], None
        try:
            if (kind != "google" or u.scheme != self.url.scheme or u.netloc != self.url.netloc or
                    not u.path.startswith(self.url.path.rstrip("/") + "/") or u.query or u.fragment):
                raise ValueError("Unregistered destination")
            media = "application/json"
            c.request("POST", u.path, body=body, headers={
                "Content-Type": media, "Accept": media, "x-goog-api-key": key, "Connection": "close"})
            with c.getresponse() as stream:
                status = stream.status
                headers = {k: stream.headers[k] for k in ("Retry-After", "Content-Type") if k in stream.headers}
                while block := stream.readline():
                    chunks.append(block)
                if stream.length:
                    failure = "IncompleteRead"
        except (OSError, HTTPException) as exc:
            failure = type(exc).__name__
        finally:
            c.close()
        return status, headers, b"".join(chunks), failure


class PrepareBeforeIntent:
    """Mixin for one sequential Google worker. Injected offline senders use no sockets."""

    def __init__(self, *args, **options):
        custom = "sender" in options
        super().__init__(*args, **options)
        self.channel = None
        if not custom:
            self.channel = self.sender = PreparedHTTPS(self.routes["google"], self.sleep)

    def _wait(self, kind, earliest, first):
        super()._wait(kind, earliest, first)
        if self.channel:
            self.channel.connect()

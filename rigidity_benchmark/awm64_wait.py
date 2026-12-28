"""Longer, bounded receive for previously unissued v64 main31 positions only."""

from http.client import HTTPException, IncompleteRead
from threading import Event, Lock, Thread
from time import monotonic
from urllib import error, parse, request
import ssl

from .awm64_join import MODEL
from .awm64_ledger import check
from .durable_native import NoRedirect


WAIT_SECONDS = 900


def _receive(opener, req, limit, clock):
    """One client attempt. Return all bytes observed before the deadline.

    The socket timeout alone cannot bound a series of slow reads. Only the
    caller records the receipt. An unanswered send never opens a second socket.
    """
    end = clock() + limit
    done, lock = Event(), Lock()
    chunks = []
    status, headers, failure = None, {}, None

    def receive():
        nonlocal status, headers, failure
        try:
            left = end - clock()
            if left <= 0 or done.is_set():
                raise TimeoutError
            try:
                response = opener.open(req, timeout=left)
            except error.HTTPError as exc:
                response = exc
            with response as stream:
                with lock:
                    if done.is_set() or clock() >= end:
                        raise TimeoutError
                    status = getattr(stream, "status", None) or stream.code
                    headers = {k: stream.headers[k] for k in ("Retry-After", "Content-Type")
                               if k in stream.headers}
                while True:
                    block = stream.read1(65536)
                    with lock:
                        if done.is_set() or clock() >= end:
                            raise TimeoutError
                        if not block:
                            if getattr(stream, "length", 0):
                                raise IncompleteRead(b"")
                            break
                        chunks.append(block)
        except IncompleteRead as exc:
            with lock:
                if not done.is_set():
                    chunks.append(exc.partial)
                failure = "IncompleteRead"
        except (error.URLError, HTTPException, OSError) as exc:
            failure = type(exc).__name__
        except Exception:
            failure = "ReceiverError"
        finally:
            done.set()

    Thread(target=receive, daemon=True).start()
    ready = done.wait(max(0, end - clock()))
    with lock:
        if not ready:
            done.set()
        return status, dict(headers), b"".join(chunks), failure if ready else "TimeoutError"


def send(url, body, key, kind):
    """As in the frozen native client, never follow redirects or vary the body."""
    target = parse.urlsplit(url)
    check(kind == "google" and target.scheme == "https" and target.hostname
          and not target.username and not target.password and not target.fragment
          and not target.query and target.path.endswith(f"/models/{MODEL}:generateContent"),
          "Wrong v64 receiver")
    req = request.Request(url, data=body, headers={
        "Content-Type": "application/json", "x-goog-api-key": key, "Accept": "application/json",
    })
    opener = request.build_opener(NoRedirect(), request.HTTPSHandler(context=ssl.create_default_context()))
    return _receive(opener, req, WAIT_SECONDS, monotonic)

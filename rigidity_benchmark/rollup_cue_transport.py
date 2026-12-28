"""The v65 Google receiver. The private custodian supplies the approved origin."""

import ssl
from time import monotonic
from urllib import request
from urllib.parse import urlsplit

from .awm64_ledger import check
from .awm64_wait import WAIT_SECONDS, _receive
from .durable_native import NoRedirect
from .rollup_cue_design import MODEL


def receiver(origin):
    target = urlsplit(origin)
    check(target.scheme == "https" and target.hostname and target.path in ("", "/")
          and target.username is None and target.password is None
          and not target.query and not target.fragment and WAIT_SECONDS == 900,
          "Invalid cue receiver")
    expected = origin.rstrip("/") + f"/v1beta/models/{MODEL}:generateContent"
    context = ssl.create_default_context()

    def send(url, body, key, kind):
        check(kind == "google" and url == expected and key, "Wrong cue endpoint")
        req = request.Request(url, data=body, headers={
            "Content-Type": "application/json", "x-goog-api-key": key, "Accept": "application/json",
        })
        opener = request.build_opener(NoRedirect(), request.HTTPSHandler(context=context))
        return _receive(opener, req, WAIT_SECONDS, monotonic)

    return send

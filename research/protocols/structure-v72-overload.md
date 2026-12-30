# v72 · a confirmed service refusal during dependency scheduling

The GPT-5.6 Luna scheduling panel paused after 775 of 1,024 held-out
decisions. The connection returned HTTP 200 and a stream with two matching
error records. The server explicitly marked the response as failed due to
overload. Both records specified a delay of 365 seconds. The stream contained
no actions or reported usage. The failed physical attempt counts against the
original cap. Its token and billing totals remain unknown.

Before resuming, bind the original intent, request, payload, receipt, raw
stream, frozen inputs and decision order. Keep the original receipt intact,
including its empty client retry timestamp. An independent, local review
manifest authorizes only the exact receipt digest. Both the transport and
offline archive verifier must derive the same retry boundary from the two
matching server headers. Wait at least the specified delay plus one second
after the end of the failed stream. Reuse the same logical request, identical
bytes, model, route and account. A bare HTTP 200, an unconfirmed delivery,
a partial answer, or a task rejection never qualifies for this exception.

At the pause, 903 calls had terminal receipts and 905 physical attempts had
been made. The reviewed call and the 248 unopened calls share the remaining
375 physical attempts. Preserve all earlier receipts and include every
attempt in final accounting. Keep the registered 32 histories, 1,024 test
assignments, tasks, four memory conditions, inference and manuscript rule
unchanged. The separate interrupted Gemini practice remains excluded under
the [existing missing-history rule](structure-v72-interruption.md).

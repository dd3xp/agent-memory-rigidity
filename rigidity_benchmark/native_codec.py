"""Normalize original Google JSON and Responses SSE without inventing usage."""
import json


def blank_usage():
    return {"input_tokens":None,"output_tokens":None,"output_tokens_details":{"reasoning_tokens":None}}


def enforce_output_budget(provider):
    # Subscription Responses does not accept a provider-side token cap.
    # Reject an over-budget answer before the task can consume its actions.
    tokens=(provider.get("usage") or {}).get("output_tokens")
    if provider.get("status")=="completed" and type(tokens) is int and tokens>8192:
        provider["status"]="output_limit"
        provider["output_budget_rejection"]={"reported_output_tokens":tokens,"cap":8192}
    return provider


def decode_google(raw):
    try:
        value=json.loads(raw)
    except ValueError:
        return {"error":"incomplete_native_json","usage":blank_usage()}
    usage=value.get("usageMetadata") or {}
    candidate_tokens,thoughts=usage.get("candidatesTokenCount"),usage.get("thoughtsTokenCount")
    output=candidate_tokens+thoughts if type(candidate_tokens) is int and type(thoughts) is int else None
    normalized={"input_tokens":usage.get("promptTokenCount"),"output_tokens":output,
                "output_tokens_details":{"reasoning_tokens":thoughts}}
    candidates=value.get("candidates") or []
    if len(candidates)!=1:
        return {"error":"unknown_native_candidates","usage":normalized}
    candidate=candidates[0];finish=candidate.get("finishReason")
    statuses={"STOP":"completed","MAX_TOKENS":"output_limit","SAFETY":"blocked","RECITATION":"blocked"}
    if finish not in statuses:
        return {"error":"unknown_native_finish","usage":normalized,"finish_reason":finish}
    text="".join(p.get("text","") for p in candidate.get("content",{}).get("parts",[]) if not p.get("thought",False))
    return enforce_output_budget({"id":value.get("responseId"),"model":value.get("modelVersion"),"status":statuses[finish],
            "response":text,"reported_effort":None,"usage":normalized,"native_usage":usage,"finish_reason":finish})


def decode_responses(raw):
    latest_usage=blank_usage()
    for line in raw.splitlines():
        if not line.startswith(b"data:"):continue
        body=line[5:].strip()
        if body==b"[DONE]":continue
        try:event=json.loads(body)
        except ValueError:continue
        response=event.get("response") or {}
        if response.get("usage"):latest_usage=response["usage"]
        kind=event.get("type")
        output_limit=(kind=="response.incomplete" and
                      (response.get("incomplete_details") or {}).get("reason")=="max_output_tokens")
        if kind=="response.completed" or output_limit:
            text="".join(p.get("text","") for item in response.get("output",[]) if item.get("type")=="message"
                         for p in item.get("content",[]) if p.get("type")=="output_text")
            return enforce_output_budget({"id":response.get("id"),"model":response.get("model"),
                    "status":"output_limit" if output_limit else response.get("status"),
                    "response":text,"reported_effort":(response.get("reasoning") or {}).get("effort"),
                    "usage":response.get("usage") or blank_usage()})
        if kind in ("response.failed","error"):
            return {"error":kind,"usage":latest_usage}
    return {"error":"incomplete_responses_stream","usage":latest_usage}


def decode(kind,raw):
    return {"google":decode_google,"responses":decode_responses}[kind](raw)


def http_failure(status,raw,retry_after=None):
    code=None
    try:
        body=json.loads(raw);candidate=(body.get("error") or {}).get("code")
        if isinstance(candidate,(int,str)):code=candidate
    except (ValueError,AttributeError):pass
    return {"error":"http","status":status,"error_code":code,
            "retry_after":retry_after,"usage":blank_usage()}


def attempt_projection(provider,receipt_sha256):
    status=("http_"+str(provider["status"])) if provider.get("error")=="http" else provider.get("error") or provider.get("status","unknown")
    usage=provider.get("usage") or {}
    return {"status":status,"receipt_sha256":receipt_sha256,
            "usage":{"input_tokens":usage.get("input_tokens"),"output_tokens":usage.get("output_tokens"),
                     "reasoning_tokens":(usage.get("output_tokens_details") or {}).get("reasoning_tokens")}}

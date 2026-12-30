"""Strict HTTPS, durable same-byte RPC recovery and independent raw replay."""
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from threading import Lock
from urllib import request, error, parse
import json, os, ssl, time

from research.build_reuse import canonical, digest
from .native_codec import decode, http_failure, attempt_projection, blank_usage
from .runner import Reply, load, save


class InfrastructurePause(RuntimeError):
    """Requires diagnosis; never a scored task failure."""


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def send(url,body,key,kind,*,timeout=180):
    if parse.urlsplit(url).scheme!="https":
        raise ValueError("Native research routes require HTTPS")
    headers={"Content-Type":"application/json"}
    headers["x-goog-api-key" if kind=="google" else "Authorization"]=key if kind=="google" else "Bearer "+key
    headers["Accept"]="application/json" if kind=="google" else "text/event-stream"
    opener=request.build_opener(NoRedirect(),request.HTTPSHandler(context=ssl.create_default_context()))
    chunks=[];status=None;selected={};failure=None
    try:
        with opener.open(request.Request(url,data=body,headers=headers),timeout=timeout) as stream:
            status=stream.status
            selected={k:stream.headers[k] for k in ("Retry-After","Content-Type") if k in stream.headers}
            while True:
                block=stream.readline()
                if not block:break
                chunks.append(block)
    except error.HTTPError as exc:
        status=exc.code;chunks=[exc.read()]
        selected={k:exc.headers[k] for k in ("Retry-After","Content-Type") if k in exc.headers}
    except (error.URLError,OSError) as exc:
        failure=type(exc).__name__
    return status,selected,b"".join(chunks),failure


def write_bytes_once(path,raw):
    if path.exists():
        if path.read_bytes()!=raw:raise ValueError("Frozen bytes differ: "+path.name)
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+".part")
    with temp.open("xb") as stream:
        stream.write(raw);stream.flush();os.fsync(stream.fileno())
    temp.replace(path)


def utc(timestamp):
    return datetime.fromtimestamp(timestamp,timezone.utc).isoformat()


def retry_delay(provider,headers,now,ordinal):
    if provider.get("error")=="http" and provider.get("status") in (429,500,502,503,504):
        retry=headers.get("Retry-After")
        if retry:
            try:
                seconds=float(retry)
            except (TypeError,ValueError):
                try:seconds=parsedate_to_datetime(retry).timestamp()-now
                except (TypeError,ValueError,OverflowError):return None
            return max(1,seconds+1)
        return min(60,3*2**min(ordinal-1,4)) if provider["status"]!=429 else 60
    if provider.get("error") in ("incomplete_native_json","incomplete_responses_stream","incomplete_network_read") and ordinal<6:
        return min(60,3*2**(ordinal-1))
    return None


def normalize(kind,status,headers,raw,failure,*,decoder=decode):
    if status!=200:
        if status is not None:return http_failure(status,raw,headers.get("Retry-After"))
        return {"error":failure or "network_without_response","usage":blank_usage()}
    if failure:return {"error":"incomplete_network_read","usage":blank_usage(),"network_error":failure}
    return decoder(kind,raw)


def receipt_deadline(root,meta):
    provider=meta["provider"]
    if provider.get("error")=="error":
        from .stream_overload import reviewed_deadline
        return reviewed_deadline(root,meta)
    delay=retry_delay(provider,meta["headers"],meta["completed_unix"],meta["ordinal"])
    return meta.get("retry_at_unix") if delay is not None else None


def attempt_binding(root,req,meta):
    if (meta["request_sha256"],meta["payload_sha256"])==(req.sha256,req.payload_sha256):
        return "current"
    proof=root/"operator-request-repair-v1.json"
    if not proof.exists():
        raise ValueError("Attempt has different native request bytes")
    repairs=load(proof)["repairs"]
    if req.slot not in repairs or req.model!="gpt-6-luna" or req.kind!="responses" or meta["ordinal"]!=1:
        raise ValueError("No approved exact operator format repair")
    repair=repairs[req.slot]
    old_body=(root/repair["old_body"]).read_bytes()
    old_meta=load(root/repair["old_metadata"])
    if (digest(old_body)!=repair["old_payload_sha256"] or
            digest((root/repair["old_metadata"]).read_bytes())!=repair["old_metadata_sha256"] or
            meta["request_sha256"]!=old_meta["request_sha256"] or
            meta["payload_sha256"]!=old_meta["payload_sha256"] or
            old_meta["content_sha256"]!=req.content_sha256):
        raise ValueError("Operator repair does not preserve original evidence or prompt")
    value=json.loads(old_body)
    if value.pop("max_output_tokens",None)!=8192 or canonical(value)!=req.wire_bytes():
        raise ValueError("Operator repair changed more than the unsupported transport field")
    rejected=(root/"attempts"/meta["raw_response"]).read_bytes()
    error_body=json.loads(rejected).get("error") or {}
    if (meta["http_status"]!=400 or error_body.get("message")!=
            "max_output_tokens is unsupported by this subscription route"):
        raise ValueError("Unknown 400 is not an authorized format repair")
    return "operator_format_v1"


class NativeArchive:
    def __init__(self,root):
        self.root=Path(root);self.slots=set();self.attempts=set()

    def __call__(self,req):
        result=load(self.root/"results"/(req.slot+".json"))
        if (result["model"],result["request_sha256"],result["payload_sha256"])!=(req.model,req.sha256,req.payload_sha256):
            raise ValueError("Another native request owns this paid receipt")
        if req.slot in self.slots:raise ValueError("Decision reconstructed twice")
        if (self.root/"requests"/(req.slot+".body")).read_bytes()!=req.wire_bytes():
            raise ValueError("Original provider body changed")
        attempts=[]
        final=None
        for ordinal,name in enumerate(result["receipt_paths"],1):
            if name!=f"{req.slot}.attempt-{ordinal}.json" or name in self.attempts:
                raise ValueError("Physical attempt order or ownership differs")
            path=self.root/"attempts"/name;meta=load(path)
            if (meta["slot"],meta["ordinal"],meta["model"])!=(req.slot,ordinal,req.model):
                raise ValueError("Attempt is not the same model/RPC")
            binding=attempt_binding(self.root,req,meta)
            raw=(self.root/"attempts"/meta["raw_response"]).read_bytes()
            if digest(raw)!=meta["raw_sha256"]:raise ValueError("Original native raw bytes changed")
            provider=normalize(req.kind,meta["http_status"],meta["headers"],raw,meta["network_error"],
                               decoder=getattr(req, "decode_response", decode))
            if provider!=meta["provider"]:raise ValueError("Independent native parser differs")
            if final is not None:
                if "error" not in final:
                    raise ValueError("A completed call was charged again")
                if not (previous_binding=="operator_format_v1" and binding=="current"):
                    not_before=receipt_deadline(self.root,previous_meta)
                    if not_before is None or meta["started_unix"] < not_before:
                        raise ValueError("Retry does not honor the original known-error/backoff boundary")
            final=provider
            previous_meta=meta
            previous_binding=binding
            projected=attempt_projection(provider,digest(path.read_bytes()))
            if binding=="operator_format_v1":
                projected["operator_transport_format_repair"]=True
                projected["original_payload_sha256"]=meta["payload_sha256"]
                projected["canonical_payload_sha256"]=req.payload_sha256
            attempts.append(projected)
            self.attempts.add(name)
        if final is None or final.get("error") or final.get("model")!=req.model or not final.get("id"):
            raise ValueError("Terminal native provider identity is not verified")
        if final["status"]!=result["status"]:raise ValueError("Terminal provider status differs")
        self.slots.add(req.slot)
        return Reply(req.model,final["status"],final.get("response"),tuple(attempts),
                     final["id"],final.get("reported_effort"))

    def complete(self):
        slots={p.stem for p in (self.root/"results").glob("formal-*.json") if p.stem!="formal-000"}
        attempts={p.name for p in (self.root/"attempts").glob("*.json")}
        bodies={p.stem for p in (self.root/"requests").glob("*.body")}
        if slots!=self.slots or bodies!=self.slots or attempts!=self.attempts:
            raise ValueError("Unaccounted paid decisions or physical attempts remain")


class DurableNative:
    def __init__(self,root,allowed,routes,keys,*,sender=send,clock=time.time,sleeper=time.sleep,wait_budget=604800):
        self.root=Path(root);self.allowed=allowed;self.routes=routes;self.keys=keys
        self.sender=sender;self.clock=clock;self.sleep=sleeper;self.wait_budget=wait_budget
        self.lock=Lock();self.next_allowed={"google":0,"responses":0}
        for name in ("requests","attempts","results"):(self.root/name).mkdir(parents=True,exist_ok=True)

    def retry_after(self, provider, headers, ordinal):
        return retry_delay(provider, headers, self.clock(), ordinal)

    def _wait(self,kind,earliest,first):
        with self.lock:self.next_allowed[kind]=max(earliest,self.next_allowed[kind])
        while True:
            with self.lock:target=self.next_allowed[kind]
            now=self.clock()
            if now-first>self.wait_budget or target-first>self.wait_budget:
                raise InfrastructurePause("Independent infrastructure wait window exhausted")
            if now>=target:return
            self.sleep(min(5,target-now))

    def __call__(self,req):
        if req.slot not in self.allowed or self.allowed[req.slot]["model"]!=req.model:
            raise ValueError("Unregistered paid model/slot")
        write_bytes_once(self.root/"requests"/(req.slot+".body"),req.wire_bytes())
        metadata={"slot":req.slot,"model":req.model,"kind":req.kind,"path":req.path,
                  "request_sha256":req.sha256,"payload_sha256":req.payload_sha256,
                  "content_sha256":req.content_sha256,"effort_requested":"high",**self.allowed[req.slot]}
        write_bytes_once(self.root/"requests"/(req.slot+".json"),canonical(metadata)+b"\n")
        terminal=self.root/"results"/(req.slot+".json")
        if terminal.exists():return NativeArchive(self.root)(req)
        ordinal=1;names=[];first=self.clock();earliest=0
        while True:
            name=f"{req.slot}.attempt-{ordinal}.json"
            target=self.root/"attempts"/name
            intent=self.root/"attempts"/f"{req.slot}.attempt-{ordinal}.started"
            if target.exists():
                previous=load(target)
                binding=attempt_binding(self.root,req,previous)
                names.append(name);first=min(first,previous["started_unix"])
                if not previous["provider"].get("error"):
                    provider=previous["provider"];break
                earliest=receipt_deadline(self.root,previous) or 0
                if binding=="operator_format_v1":earliest=self.clock()
                if not earliest:raise InfrastructurePause("Historical unknown transport error requires diagnosis")
                ordinal+=1;continue
            if intent.exists():raise InfrastructurePause("Unresolved send intent: usage and delivery are unknown")
            self._wait(req.kind,earliest,first)
            started=self.clock()
            save(intent,{"slot":req.slot,"model":req.model,"request_sha256":req.sha256,
                         "payload_sha256":req.payload_sha256,"ordinal":ordinal,"utc":utc(started)})
            status,headers,raw,failure=self.sender(self.routes[req.kind]+req.path,req.wire_bytes(),self.keys[req.kind],req.kind)
            provider=normalize(req.kind,status,headers,raw,failure,
                               decoder=getattr(req, "decode_response", decode))
            raw_name=f"{req.slot}.attempt-{ordinal}.response"
            write_bytes_once(self.root/"attempts"/raw_name,raw)
            delay=self.retry_after(provider,headers,ordinal)
            retry_at=self.clock()+delay if delay is not None else None
            save(target,{"slot":req.slot,"ordinal":ordinal,"model":req.model,"kind":req.kind,
                         "request_sha256":req.sha256,"payload_sha256":req.payload_sha256,
                         "started_unix":started,"started_utc":utc(started),"completed_unix":self.clock(),"completed_utc":utc(self.clock()),
                         "http_status":status,"headers":headers,"network_error":failure,
                         "raw_response":raw_name,"raw_sha256":digest(raw),"provider":provider,
                         "retry_at_unix":retry_at})
            names.append(name)
            if not provider.get("error"):break
            if retry_at is None:
                raise InfrastructurePause("Unknown native transport error; inspect original private raw receipt")
            earliest=retry_at;ordinal+=1
        if provider.get("model")!=req.model or not provider.get("id") or provider.get("reported_effort") not in (None,"high"):
            raise InfrastructurePause("Actual native provider model/identity/effort differs")
        save(terminal,{"slot":req.slot,"model":req.model,"request_sha256":req.sha256,
                       "payload_sha256":req.payload_sha256,"receipt_paths":names,
                       "status":provider["status"],"utc":utc(self.clock())})
        return NativeArchive(self.root)(req)

from pathlib import Path
from tempfile import TemporaryDirectory
import json,unittest

from rigidity_benchmark.native_codec import decode_google,decode_responses
from rigidity_benchmark.native_requests import NativeRequest
from rigidity_benchmark.durable_native import DurableNative,NativeArchive,InfrastructurePause
from rigidity_benchmark.runner import save


def google(model="gemini-3.1-flash-lite",finish="STOP",thoughts=3):
    usage={"promptTokenCount":10,"candidatesTokenCount":4,"totalTokenCount":17}
    if thoughts is not None:usage["thoughtsTokenCount"]=thoughts
    return json.dumps({"modelVersion":model,"responseId":"native-id",
          "candidates":[{"finishReason":finish,"content":{"parts":[{"text":'{"tool":"inspect_catalog"}',"thoughtSignature":"opaque-original-signature"}]}}],
          "usageMetadata":usage}).encode()


class NativeTransportTests(unittest.TestCase):
    def test_google_reasoning_is_an_output_subset_and_missing_stays_unknown(self):
        v=decode_google(google())
        self.assertEqual(v["usage"]["output_tokens"],7)
        self.assertEqual(v["usage"]["output_tokens_details"]["reasoning_tokens"],3)
        v=decode_google(google(thoughts=None))
        self.assertIsNone(v["usage"]["output_tokens"])
        self.assertIsNone(v["usage"]["output_tokens_details"]["reasoning_tokens"])
        self.assertIsNone(v["reported_effort"])

    def test_model_output_cap_is_a_scientific_outcome_not_a_network_retry(self):
        v=decode_google(google(finish="MAX_TOKENS"))
        self.assertEqual(v["status"],"output_limit")
        event={"type":"response.incomplete","response":{"id":"cap-id","model":"gpt-6-luna",
          "incomplete_details":{"reason":"max_output_tokens"},"reasoning":{"effort":"high"},
          "output":[],"usage":{"input_tokens":4,"output_tokens":8192}}}
        parsed=decode_responses(b"data: "+json.dumps(event).encode()+b"\n")
        self.assertEqual(parsed["status"],"output_limit")

    def test_daily_retry_after_preserves_rpc_bytes_and_unknown_failure_cost(self):
        with TemporaryDirectory() as d:
            root=Path(d);req=NativeRequest("formal-001","gemini-3.1-flash-lite",{"task":"test"})
            clock=[1000000.0];sent=[]
            def sender(url,body,key,kind):
                sent.append(body)
                if len(sent)==1:return 429,{"Retry-After":"10800"},b'{"error":{"code":"quota_exhausted"}}',None
                return 200,{},google(),None
            adapter=DurableNative(root,{req.slot:{"model":req.model,"cohort":1,"phase":"learning"}},
                {"google":"https://example.invalid"},{"google":"private"},sender=sender,
                clock=lambda:clock[0],sleeper=lambda n:clock.__setitem__(0,clock[0]+n))
            reply=adapter(req)
            self.assertEqual(sent,[req.wire_bytes(),req.wire_bytes()])
            self.assertGreaterEqual(clock[0],1010801)
            self.assertEqual(len(reply.attempts),2)
            self.assertIsNone(reply.attempts[0]["usage"]["input_tokens"])
            self.assertEqual(reply.attempts[1]["usage"]["output_tokens"],7)
            archive=NativeArchive(root);self.assertEqual(archive(req),reply);archive.complete()
            adapter(req);self.assertEqual(len(sent),2)
            raw=root/"attempts/formal-001.attempt-2.response";raw.write_bytes(b"tampered")
            with self.assertRaises(ValueError):NativeArchive(root)(req)

    def test_authentication_error_pauses_without_blind_retry_or_scoring_a_task(self):
        with TemporaryDirectory() as d:
            req=NativeRequest("formal-001","gemini-3.1-flash-lite",{})
            sends=[]
            def sender(*args):
                sends.append(True);return 401,{},b'{"error":{"code":"unauthorized"}}',None
            a=DurableNative(d,{req.slot:{"model":req.model}},{"google":"https://example.invalid"},{"google":"private"},sender=sender)
            with self.assertRaises(InfrastructurePause):a(req)
            self.assertEqual(len(sends),1)
            self.assertFalse((Path(d)/"results/formal-001.json").exists())
            with self.assertRaises(InfrastructurePause):a(req)
            self.assertEqual(len(sends),1)

    def test_unresolved_send_intent_does_not_duplicate_unknown_delivery(self):
        with TemporaryDirectory() as d:
            req=NativeRequest("formal-001","gemini-3.1-flash-lite",{})
            a=DurableNative(d,{req.slot:{"model":req.model}},{"google":"https://example.invalid"},{"google":"private"},
                            sender=lambda *args:self.fail("Unresolved intent must not be resent"))
            save(Path(d)/"attempts/formal-001.attempt-1.started",{"unknown":True})
            with self.assertRaises(InfrastructurePause):a(req)

    def test_actual_model_identity_mismatch_is_not_accepted(self):
        with TemporaryDirectory() as d:
            req=NativeRequest("formal-001","gemini-3.1-flash-lite",{})
            a=DurableNative(d,{req.slot:{"model":req.model}},{"google":"https://example.invalid"},{"google":"private"},
                            sender=lambda *args:(200,{},google("gemini-3.5-flash-lite"),None))
            with self.assertRaises(InfrastructurePause):a(req)


if __name__=="__main__":unittest.main()

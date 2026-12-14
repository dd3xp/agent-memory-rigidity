"""Exact native request bodies for the explicitly authorized model routes."""
from dataclasses import dataclass
from research.build_reuse import canonical, digest

SOURCE_MODELS = ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite")
TRANSFER_MODEL = "gpt-6-luna"
OUTPUT_CAP = 8192
INSTRUCTION = "You operate the given environment. Follow the tool protocol and optimize the stated objective."


@dataclass(frozen=True)
class NativeRequest:
    slot: str
    model: str
    content: dict

    @property
    def kind(self):
        if self.model in SOURCE_MODELS:
            return "google"
        if self.model == TRANSFER_MODEL:
            return "responses"
        raise ValueError("Model has no authorized native route")

    @property
    def path(self):
        return "/v1beta/models/"+self.model+":generateContent" if self.kind == "google" else "/v1/responses"

    def wire_bytes(self):
        text = canonical(self.content).decode("utf8")
        if self.kind == "google":
            body = {"contents":[{"role":"user","parts":[{"text":text}]}],
                    "systemInstruction":{"parts":[{"text":INSTRUCTION}]},
                    "generationConfig":{"maxOutputTokens":OUTPUT_CAP,"responseMimeType":"application/json",
                                        "thinkingConfig":{"thinkingLevel":"HIGH"}}}
        else:
            body = {"model":self.model,"input":[{"role":"user","content":[{"type":"input_text","text":text}]}],
                    "instructions":INSTRUCTION,"reasoning":{"effort":"high"},"stream":True,"store":False,
                    "max_output_tokens":OUTPUT_CAP}
        return canonical(body)

    @property
    def payload_sha256(self):
        return digest(self.wire_bytes())

    @property
    def sha256(self):
        return digest(canonical({"model":self.model,"method":"POST","path":self.path,
                                 "payload_sha256":self.payload_sha256}))

    @property
    def content_sha256(self):
        return digest(canonical(self.content))

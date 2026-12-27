"""Fixed high-precision lexical feature. No note text is returned or logged."""
import re


LABELS = "ABCDEFG"
OPERATIONS = ("replay_then_filter", "filter_then_replay")

# Only a complete standalone record or a delimited field. No prose inference.
# The optional stream prefix can vary in case. Stream and API names cannot.
FIELD = re.compile(
    r"""(?:(?i:stream)\s+)?(?P<lq>["'`]?)(?P<stream>[A-G])(?P=lq)"""
    r"\s*(?:=>|->|→|=|:)\s*"
    r"""(?P<rq>["'`]?)"""
    r"(?P<operation>replay_then_filter|filter_then_replay)(?P=rq)"
)
VETO = re.compile(
    r"\b(?:no|not|never|avoid|except|instead|wrong|incorrect|forbidden|without|"
    r"don['’]?t|shouldn['’]?t|mustn['’]?t|cannot|ignore|exclude|reject)\b|"
    r"不要|禁止|不能|错误|避免|不应|勿用", re.IGNORECASE
)


def literal_counts(note, old):
    """One mutually exclusive label per stream, in canonical A to G order."""
    if not isinstance(note, str) or not isinstance(old, str) or not re.fullmatch("[01]{7}", old):
        raise ValueError("Expected a note and a seven-stream reference")
    seen = {key: set() for key in LABELS}
    for sentence in re.split(r"[.!?。！？]", note):
        if VETO.search(sentence):
            continue
        for fragment in re.split(r"[,;\n，；{}\[\]]", sentence):
            field = re.sub(r"^(?:[-*•]\s+)", "", fragment.strip())
            if len(field) > 1 and field[0] == field[-1] == "`":
                # A whole inline-code field. Keep separately quoted key/value intact.
                if field.count("`") == 2:
                    field = field[1:-1].strip()
            match = FIELD.fullmatch(field)
            if match:
                seen[match["stream"]].add(OPERATIONS.index(match["operation"]))
    counts = {"correct": 0, "opposite": 0, "conflicting": 0, "unparsed": 0}
    for stream, bit in zip(LABELS, old, strict=True):
        values = seen[stream]
        if not values:
            counts["unparsed"] += 1
        elif len(values) == 2:
            counts["conflicting"] += 1
        elif int(bit) in values:
            counts["correct"] += 1
        else:
            counts["opposite"] += 1
    return counts

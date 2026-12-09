"""Request a length correction to an archived model-written revision."""

from authored_prior_workflow import MAX_WORDS


def compression_task(draft):
    if not isinstance(draft, str) or len(draft.split()) <= MAX_WORDS:
        raise ValueError("A length correction requires an overlength draft")
    return {
        "task": {
            "objective": "Shorten the draft to about 105 words. Preserve its substantive rules, "
                         "conditions and safeguards. Use only the text of the draft.",
            "response_format": 'Return exactly {"plan":[["save_workflow_memory","the complete shortened note"]]}. '
                               f'The saved note may contain at most {MAX_WORDS} whitespace-delimited words.',
        },
        "draft_to_shorten": draft,
    }

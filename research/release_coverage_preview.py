"""Construct comparable preview cards from a verified wide artifact's coverage."""

MODES = ("covered_only", "covered_and_remaining")
REPORT_BYTES = 768


def coverage_cards(required, covered):
    if len(set(required)) != len(required) or len(set(covered)) != len(covered) or not set(covered) < set(required):
        raise ValueError("A preview must show actual partial coverage of a unique goal set")
    common = {"artifact": "bundle-wide", "components_if_read": list(covered)}
    return {
        "covered_only": common,
        "covered_and_remaining": {**common, "required_components_outside_this_artifact":
                                  [part for part in required if part not in covered]},
    }


def with_preview(request, card):
    return {**request, "task": {**request["task"], "observed_bundle_coverage_preview": {
        "charged_read_bytes": REPORT_BYTES,
        "contents": card,
    }}}

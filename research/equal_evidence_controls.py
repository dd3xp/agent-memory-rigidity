"""Remove the procedural note while preserving the observed facts and task."""

from authored_prior_workflow import history_context


def facts_only_request(request):
    reference = request["optional_historical_reference"]
    if reference.keys() != {"observed_history", "model_authored_workflow_from_that_history"}:
        raise ValueError("The original comparison must have exactly facts and a model-authored procedure")
    return {**request, "optional_historical_reference": history_context(reference["observed_history"])}

"""Replay a release continuation with its actual previously read artifacts retained."""

from evidence_selectivity import play_commit


def replay_repair(case, profile, world, evidence, prior_reads, prior_bytes, new_plan):
    """Return the release and the charges for reads after the original rejection."""
    if not prior_reads or any(read[0] != "read" for read in prior_reads):
        raise ValueError("A retained prefix must consist of actual artifact reads")
    plan = new_plan if isinstance(new_plan, list) else []
    result = play_commit(case, profile, world, evidence, [*prior_reads, *plan])
    kept = result["trace"][:len(prior_reads)]
    added = result["trace"][len(prior_reads):]
    if ([["read", step["alias"]] for step in kept] != prior_reads
            or sum(step["read_bytes"] for step in kept) != prior_bytes
            or kept[-1]["after_mask"].bit_count() != 7):
        raise ValueError("The replay does not preserve the actual seven-component prefix")
    return result, {
        "new_artifact_read_bytes": sum(step["read_bytes"] for step in added),
        "new_reads": len(added),
        "new_redundant_read_bytes": sum(step["read_bytes"] for step in added if not step["new_components"]),
    }

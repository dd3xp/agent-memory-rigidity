"""Independent eight-history replication of the count-only observation intervention."""

from . import count_disclosure as engine

STUDY = "release-v2-count-replication"
SEED = 2026121223
COHORTS = 8
SPEC = engine.CountStudy(STUDY, SEED, COHORTS)
TRAINING_SLOTS = SPEC.training_slots
MAX_CALLS = SPEC.max_calls
NATURAL = SPEC.natural_tasks
public_report = engine.public_report
dry_adapter = engine.dry_adapter


def prepare(root):
    return engine.prepare(root, spec=SPEC)


def run(root, adapter, *, workers=1, scripted=False):
    return engine.run(root, adapter, workers=workers, scripted=scripted, spec=SPEC)


if __name__ == "__main__":
    engine.main(spec=SPEC)

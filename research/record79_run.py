"""The sole v79 request change is a fixed formatting instruction at workflow writing."""
from research.build_reuse import canonical, digest
from research.check_feasibility77 import check
from research.feasibility77_run import DOMAINS, Panel
from rigidity_benchmark.structure72_request import Request


def format_request(request, instruction):
    """Never supply a plan, copy a receipt into memory, or edit a returned note."""
    if request.content["operation"] != "save_workflow_memory":
        return request
    check(type(instruction) is str and 0 < len(instruction) <= 512 and
          instruction.isascii() and instruction.isprintable(), "format instruction")
    content = dict(request.content)
    content["assignment"] += " " + instruction
    return Request(request.slot, request.model, content)


def witnessed(note, practice):
    """Count a first-line order only when this history contains that accepted submission."""
    if not isinstance(note, str) or not note.strip():
        return False
    line = note.strip().splitlines()[0].strip()
    return any(entry is not None and entry["receipt"]["delivered"] and
               entry["receipt"]["plan"] == line for entry in practice)


def record_coverage(records):
    check(len(records) == 64, "all assigned histories required")
    matches = sum(witnessed(row["note"], row["result"]["practice"]) for row in records)
    return dict(assigned=len(records), exact=matches, passes=matches >= 56)


class RecordPanel(Panel):
    def __init__(self, root, allocation, adapter, instruction):
        super().__init__(root, allocation, adapter)
        self.instruction = instruction

    def issue(self, request):
        return super().issue(format_request(request, self.instruction))


def execute(root, allocations, clients, *, replay, instruction):
    """Use the inherited blind panel, delivery ledger and native replay in both domains."""
    panels = [RecordPanel(root/d, allocations[d], clients[d], instruction) for d in DOMAINS]
    check(all(p.replay is replay for p in panels), "mixed live and replay")
    frozen = {p.domain: p.acquire() for p in panels}
    panels[0].record("both-frozen", dict(sha256=digest(canonical(frozen))))
    for p in panels:
        p.tests(frozen[p.domain])
    check(panels[0].ids.isdisjoint(panels[1].ids), "response identity across domains")
    if replay:
        return {p.domain: p.verify() for p in panels}
    return {p.domain: dict(physical=p.client.started, retries=p.client.extra) for p in panels}

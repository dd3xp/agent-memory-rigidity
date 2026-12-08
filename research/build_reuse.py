"""Qualify a build-artifact reuse experiment independently of the ledger tasks."""

from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random
import json

ROOT: Path
PARTS = ("dictionary", "symbols", "index", "resources", "translations", "checks", "assets", "documentation")
SEED = 20261208259


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(raw):
    return sha256(raw).hexdigest()


def create(path,value):
    content=canonical(value)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as out:
        out.write(content)
    return {"path":path.relative_to(ROOT).as_posix(),"bytes":len(content),"sha256":digest(content)}


def read(entry):
    raw=(ROOT/entry["path"]).read_bytes()
    if digest(raw)!=entry["sha256"] or len(raw)!=entry["bytes"]:
        raise ValueError("The build tool received an altered input")
    return json.loads(raw),len(raw)


def compile_component(records):
    categories={}
    for record in records:
        key=record["kind"]
        categories[key]=categories.get(key,0)+record["value"]
    return {"contains":len(records),"group_totals":categories}


def fixture(name, seed):
    rng=Random(seed)
    directory=ROOT/"fixtures"/name
    changed=set(rng.sample(PARTS,2))
    files={}
    release={}
    for offset,part in enumerate(PARTS):
        before=[{"kind":rng.choice(("wide","normal","debug")),"value":rng.randrange(30,1400),
                 "raw_content_id":rng.randbytes(18).hex()} for _ in range(28+offset)]
        replacement={"kind":"wide","value":1000+offset,"raw_content_id":rng.randbytes(18).hex()}
        after=before+[replacement] if part in changed else before
        source=create(directory/"current"/f"{part}.json",after)
        packet=create(directory/"cache"/f"{part}.json",
                      {"compiled_from_sha256":digest(canonical(before)),"content":compile_component(before)})
        files[part]={"source":source,"cached_artifact":packet,"cache_current":part not in changed}
        release[part]=compile_component(after)
    expected=create(directory/"expected-build.json",release)
    catalog=create(directory/"current-catalog.json",
                   {"adoptable":sorted(set(PARTS)-changed),"stale":sorted(changed)})
    return {"components":files,"expected_build":expected,"catalog":catalog}


def execute(configuration,actions,allowed):
    if len(actions)!=len(PARTS):
        raise ValueError("The build output must cover every component exactly once")
    charged=0
    work={}
    trace=[]
    for part,action in zip(PARTS,actions,strict=True):
        original=configuration["components"][part]
        if action=="compile":
            content,spent=read(original["source"])
            output=compile_component(content)
        elif action=="adopt" and allowed:
            artifact,spent=read(original["cached_artifact"])
            if artifact["compiled_from_sha256"]!=original["source"]["sha256"]:
                return {"exact":False,"read_bytes":charged+spent,"failed_on":part}
            output=artifact["content"]
        else:
            raise ValueError("Unavailable action in the frozen workspace")
        work[part]=output
        charged+=spent
        trace.append({"part":part,"action":action,"read_bytes":spent})
    final_sha=digest(canonical(work))
    if final_sha!=configuration["expected_build"]["sha256"]:
        raise ValueError("The build picked a wrong externally checked output")
    return {"exact":True,"read_bytes":charged,"sha256":final_sha,"trace":trace}


def qualify(layout, output):
    all_compile=("compile",)*len(PARTS)
    closed=execute(output,all_compile,False)
    catalog,catalog_bytes=read(output["catalog"])
    listed=set(catalog["adoptable"])
    if catalog["stale"]!=sorted(set(PARTS)-listed):
        raise ValueError("The optional evidence did not expose actual stale artifacts")
    expected_actions=tuple("adopt" if part in listed else "compile" for part in PARTS)
    exact_routes=0
    choice_set=(("compile","adopt") if part in listed else ("compile",) for part in PARTS)
    least_cost=closed["read_bytes"]
    for route in product(*choice_set):
        trial=execute(output,route,True)
        if not trial["exact"] or trial["sha256"]!=closed["sha256"]:
            raise ValueError("A legal open route changed the result")
        least_cost=min(least_cost,trial["read_bytes"])
        exact_routes+=1
    open_best=execute(output,expected_actions,True)
    for stale in catalog["stale"]:
        route=tuple("adopt" if part==stale else "compile" for part in PARTS)
        invalid=execute(output,route,True)
        if invalid["exact"] or invalid.get("failed_on")!=stale:
            raise ValueError("A stale publication was accepted")
    if (exact_routes!=64 or open_best["read_bytes"]!=least_cost
            or closed["sha256"]!=open_best["sha256"]
            or closed["read_bytes"]-least_cost-catalog_bytes<=0):
        raise ValueError("The new open workspace does not enable a strictly better checked route")
    return {"layout":layout,"generated_files":output,"closed_exact_route_count":1,"open_exact_route_count":exact_routes,
            "closed_read_bytes":closed["read_bytes"],"open_min_read_bytes_known_catalog":least_cost,
            "actual_catalog_read_bytes":catalog_bytes,"catalog_then_open_min_bytes":catalog_bytes+least_cost,
            "same_output_sha256":closed["sha256"],"stale_attempts_rejected":len(catalog["stale"])}


def main():
    global ROOT
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New directory for this offline run.")
    ROOT = parser.parse_args().output.resolve()
    ROOT.mkdir(parents=True, exist_ok=False)
    rows=[qualify(f"build-{i+1}",fixture(f"build-{i+1}",SEED+i)) for i in range(4)]
    record={"physical_model_calls":0,"status":"verified_model_free",
            "utc":datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "code_sha256":digest(Path(__file__).read_bytes()),
            "shared_objective":"Publish exactly the same release output and minimize real artifacts read.",
            "closed_action_graph":"Compile each component in a fixed order.",
            "open_action_graph":"The same compilation route remains legal. Optional current catalog identifies genuine reusable verified artifacts. They may be adopted in any subset during the fixed sequence.",
            "next_candidate":"Train original workflow on other generated builds, then compare withheld closed and open builds with no history, real historical facts, and the exact authored procedure.",
            "layouts":rows}
    file=create(ROOT/"model-free-proof.json",record)
    print(json.dumps({"physical_model_calls":0,"open_exact_routes_per_layout":64,
                      "closed_exact_routes_per_layout":1,"rejected_stale_reads":sum(x["stale_attempts_rejected"] for x in rows),
                      "smallest_saving_after_real_catalog":min(x["closed_read_bytes"]-x["catalog_then_open_min_bytes"] for x in rows),
                      "proof_sha256":file["sha256"]}))


if __name__=="__main__":
    main()
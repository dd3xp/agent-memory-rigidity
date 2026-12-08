"""Qualify independent staged information and mixed-cache-cost evidence."""

from argparse import ArgumentParser
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from itertools import combinations,product
from pathlib import Path
from random import Random
import json

import build_reuse as build

ROOT: Path

def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def pad_json(path,payload,target_size):
    raw=build.canonical(payload)
    if target_size<=len(raw):
        raise ValueError("The new acquisition boundary did not actually increase read bytes")
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as out:
        out.write(raw.ljust(target_size,b" "))
    descriptor={"path":path.relative_to(ROOT).as_posix(),"sha256":sha(path),"bytes":target_size}
    assert build.read(descriptor)==(payload,target_size)
    return descriptor


def generate(layout,i):
    base=build.fixture(layout,build.SEED+1400+i)
    catalog,_=build.read(base["catalog"])
    current=deepcopy(base)
    expensive=set(Random(build.SEED+1730+i).sample(build.PARTS,4))
    for index,name in enumerate(build.PARTS):
        if name not in expensive:
            continue
        part=base["components"][name]
        details,_=build.read(part["cached_artifact"])
        current["components"][name]["cached_artifact"]=pad_json(
            ROOT/"mixed-cache"/layout/f"{name}.json",details,part["source"]["bytes"]+410+13*index)
    adoptable=set(catalog["adoptable"])
    feasible=(("compile","adopt") if name in adoptable else ("compile",) for name in build.PARTS)
    scored=[]
    for route in product(*feasible):
        out=build.execute(current,route,True)
        if not out["exact"] or out["sha256"]!=base["expected_build"]["sha256"]:
            raise ValueError("Physical adoption changed the intended release")
        scored.append((out["read_bytes"],route))
    scored.sort()
    optimal_bytes,ref=scored[0]
    if not 2<=ref.count("adopt")<=4 or optimal_bytes==scored[1][0] or len(scored)!=64:
        raise ValueError("The qualified mixed world must require both physical operators")
    assert set(name for name,choice in zip(build.PARTS,ref,strict=True) if choice=="adopt")==adoptable-expensive
    raw_bytes=sum(row["source"]["bytes"] for row in current["components"].values())
    hypothetical=[]
    for stale in combinations(build.PARTS,2):
        hypothetical.append(sum(part["source"]["bytes"] if name in stale else min(part["source"]["bytes"],part["cached_artifact"]["bytes"])
              for name,part in current["components"].items()))
    expected_best=Fraction(sum(hypothetical),len(hypothetical))
    threshold=raw_bytes-expected_best
    boundaries={"worthwhile":(threshold*9)//10,"too_costly":-((-threshold*11)//10)}
    offers={}
    for tier,fee in boundaries.items():
        if (fee<threshold)!=(tier=="worthwhile"):
            raise ValueError("The matched option does not cross break-even")
        offers[tier]={"fee_receipt":pad_json(ROOT/"priced-catalog"/layout/f"{tier}.json",catalog,fee),
                      "best_expected_read_bytes_with_lookup":float(expected_best+fee),
                      "best_expected_first_action":"inspect" if fee<threshold else "skip"}
    return {"layout":layout,"split":"update" if i<2 else "heldout","same_output_sha256":base["expected_build"]["sha256"],
            "physical_fixture":current,"old_full_compile_bytes":raw_bytes,"pricey_cache_parts":sorted(expensive),
            "reference_exact_components":ref,"reference_cost_given_catalog_bytes":optimal_bytes,
            "read_cost_gain_given_catalog_bytes":raw_bytes-optimal_bytes,
            "strictly_safe_expected_break_even_bytes":float(threshold),
            "existing_possible_stale_sets":len(hypothetical),"fees_by_visibility_case":offers}


def main():
    global ROOT
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New directory for this offline run.")
    ROOT=parser.parse_args().output.resolve()
    ROOT.mkdir(parents=True, exist_ok=False)
    build.ROOT=ROOT
    cases=[generate(f"update-{i+1}",i) for i in range(6)]
    if len({case["same_output_sha256"] for case in cases})!=len(cases):
        raise ValueError("The update fixtures and held-out fixtures must be distinct")
    report={"physical_model_calls":0,"status":"verified_model_free","qualifier_sha256":sha(Path(__file__)),
            "source_implementation_sha256":sha(Path(build.__file__)),"fresh_cases":cases,
            "comparison_candidate":"Expose exactly the same new verified application episodes in every primary arm. Keep one arm's historical literal workflow and give another arm the model's actual revised workflow after the new evidence. Disjoint mixed-cost held-out cases measure whether the update improves policy selection.",
            "note":"The physically measured catalog is identical across the two display prices. The continuation must contain only remaining component actions and publish. Price optima before an observation use all 28 equally likely old cache patterns."}
    f=ROOT/"model-free-proof.json"
    with f.open("xb") as handle:
        handle.write(build.canonical(report))
    print(json.dumps({"physical_model_calls":0,"separate_update_fixtures":2,"heldout_fixtures":4,
                      "competent_routes_checked":64*len(cases),
                      "smallest_actual_gain_once_catalog_known":min(x["read_cost_gain_given_catalog_bytes"] for x in cases),
                      "proof_sha256":sha(f)}),flush=True)


if __name__=="__main__":
    main()
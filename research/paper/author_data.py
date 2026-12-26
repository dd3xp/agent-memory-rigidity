"""Build a numbers-only author handoff. Never consume manuscript prose or private runs."""
import csv
import hashlib
import io
import json
from pathlib import Path
import re

from .rebuild import paper_text, reconstruct

HERE = Path(__file__).resolve().parent


def table(names, rows):
    stream = io.StringIO()
    out = csv.writer(stream, lineterminator="\n")
    out.writerow(names.split())
    for row in rows:
        if len(row) != len(names.split()):
            raise ValueError("Field mismatch")
        out.writerow(row)
    return stream.getvalue().encode()


def deliveries(data):
    yield "read_cost", "workflow_plus_facts", "facts", data["read_cost"]["principal"]
    for study in ("competing", "bound", "third"):
        for name in sorted(data[study]["comparison"]):
            yield study, name, "off", data[study]["comparison"][name]
    for name in ("stable", "changed"):
        yield "tolerance", name+"_note", name+"_off", data["tolerance"][name]


def paired_rows(data):
    for study, left, right, r in deliveries(data):
        counts = [r[k] for k in ("both", "rescue", "loss", "neither")]
        n = r["n"]
        if (n != sum(counts) or r["both"]+r["rescue"] != r["treatment"]
                or r["both"]+r["loss"] != r["reference"]):
            raise ValueError("Incompatible paired delivery counts")
        yield [study, left, right, n, r["treatment"], r["reference"], *counts]


def effects(data):
    for study in ("competing", "bound", "third", "tolerance", "prices"):
        row = data[study]
        result = row["test"]
        if study in ("competing", "bound"):
            unit = "assigned_vs_rival"
            a, b = row["own"], row["rival"]
            denominator = row["exposures"]
        elif study == "third":
            unit = "loss_uniform_vs_mixed"
            a, b = (row["comparison"][k]["loss"] for k in ("uniform", "mixed"))
            denominator = result["scenes"]
        elif study == "tolerance":
            unit = "invalid_old_note_vs_off"
            a, b = (row["changed"]["old"][k] for k in ("note", "off"))
            denominator = result["scenes"]
        else:
            unit = "expensive_old_note_vs_off"
            y = row["boxes"]["reversed_multiple"]
            a, b = (y[k+"_only_old"]+y["both_old"] for k in ("note", "off"))
            denominator = y["pairs"]
        if a-b != result["net"]:
            raise ValueError("Sign convention or reported totals differ")
        yield [study, unit, a, b, denominator, result["scenes"], result["nonzero"], a-b, result["exact_tail"]]


def invoices(data):
    for key, r in sorted(data["prices"]["boxes"].items()):
        n, joint = r["pairs"], r["both_deliver"]
        yield ["prices", key, n, n, n, n, joint+r["note_only_delivers"], joint+r["off_only_delivers"],
               r["note_best"], r["off_best"], r["both_old"]+r["note_only_old"],
               r["both_old"]+r["off_only_old"], joint, r["joint_excess_difference"]]
    for key, r in sorted(data["interrupted"]["groups"].items()):
        yield ["interrupted", key, *(r[k] for k in
              ("planned", "complete", "note_observed", "off_observed", "note_delivered", "off_delivered",
               "note_best", "off_best", "note_old", "off_old", "joint", "gap"))]


def limits(data):
    row = data["interrupted"]
    old = row["old_limits"]
    if old["full_table_observed"] or row["hypothetical_rule"]["all_tables_pass"]:
        raise ValueError("Revisit interpretation of the stopped study")
    yield ["all", old["planned"], old["complete"], min(old["net_counts"]), max(old["net_counts"]),
           *row["summed_joint_cost_limits"]]
    for w, x in sorted(row["by_width"].items()):
        yield [w, x["planned"], x["paired"], *x["net"], *x["gap"]]


def consumption(data):
    r = data["read_cost"]
    for arm in ("solidified", "facts"):
        yield ["pre_catalog_old_read", arm, "", r["early_reads"][arm], r["principal"]["n"], "", "", ""]
    for key, row in sorted(r["conditional"].items()):
        yield ["reset_after_staged_read", key, "", row["resets"], row["n"], "",
               row["remaining_gap_min"], row["remaining_gap_max"]]
    for fee, widths in sorted(r["joint_changed_bytes"].items()):
        for w, value in sorted(widths.items()):
            yield ["changed_joint_read", fee, w, "", value["joint"], value["mean"], "", ""]


def source_links(bib, checked):
    entries = re.split(r"(?m)^@", bib)[1:]
    ids = set()
    for item in entries:
        key = item.split("{", 1)[1].split(",", 1)[0]
        link, = re.findall(r"url\s*=\s*\{(https://[^}]+)\}", item)
        if link.startswith("https://arxiv.org/abs/"):
            location = link.replace("/abs/", "/pdf/")
        elif link == "https://doi.org/10.1016/j.cognition.2008.05.005":
            location = "https://pubmed.ncbi.nlm.nih.gov/18565505/"
        else:
            raise ValueError("Specify a public verification location")
        if key in ids or checked.count("]("+location+")") != 1:
            raise ValueError("Missing or ambiguous citation trail")
        ids.add(key)
        row, = [s for s in checked.splitlines() if "]("+location+")" in s]
        section = row.split("]("+location+")", 1)[1].split("|", 1)[0].strip(" ,")
        yield [key, link, location, section, "pending_author_check"]
    if len(ids) != 8:
        raise ValueError("Reconcile reference scope")


def build():
    records = reconstruct(include_interrupted=True)
    if records != json.loads((HERE/"evidence-index.json").read_bytes()):
        raise ValueError("Public results differ from the index")
    data = records["results"]
    files = {
        "delivery.csv": table("study left right pairs left_success right_success both left_only right_only neither",
                              paired_rows(data)),
        "effects.csv": table("study endpoint first second denominator scenes nonzero_scenes net exact_two_sided",
                             effects(data)),
        "reversal.csv": table("study cell planned paired note_obs off_obs note_success off_success note_best "
                              "off_best note_old off_old jointly_delivered joint_price_gap", invoices(data)),
        "partial.csv": table("width planned paired net_min net_max joint_gap_min joint_gap_max", limits(data)),
        "reads.csv": table("event condition routes count denominator mean_byte_gap remaining_gap_min remaining_gap_max",
                           consumption(data)),
        "references.csv": table("id link verification_location location_in_work review",
                                source_links(*(paper_text(HERE/name).decode() for name in
                                               ("references.bib", "related-work.md")))),
    }
    metadata = dict(before_history_exchange=True, model_calls=0, studies=sorted(data), inputs=records["inputs"],
                    controls=data["masked_fields"], results={name: hashlib.sha256(buf).hexdigest()
                                                           for name, buf in files.items()})
    files["sources.json"] = (json.dumps(metadata, sort_keys=True, indent=2)+"\n").encode()
    return files


def check():
    files = build()
    for name, content in files.items():
        if paper_text(HERE/"author-data"/name) != content:
            raise ValueError("Author data differ: "+name)
    print("Verified", len(files), "author files from public inputs. No model calls.")


if __name__ == "__main__":
    check()

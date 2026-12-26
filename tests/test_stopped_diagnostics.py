from unittest import TestCase

from research.paper.stopped_diagnostics import project
from research.paper.stopped_prices import check_invoices
from tests.test_stopped_prices import synthetic


def action(price, old=True, optimal=True):
    return dict(delivered=True, optimal=optimal, plan="synthetic", price=price,
                old=old, regret=0 if optimal else 12)


def study():
    data, rows = synthetic(), []
    for x in data["profile"]:
        changed = x["schedule"] == "reversed"
        primary = changed and x["ledger"] == "growing" and x["width"] > 1
        for i in range(6):
            old = action(34 if changed else 22, True, not primary)
            cheapest = action(22, False) if primary else old
            rows.append(dict(owner=i, primary=primary, ledger=x["ledger"], width=x["width"],
                             changed=changed, off=cheapest, note=old if i < 2 else cheapest))
    return data, rows


class StoppedDiagnostics(TestCase):
    def test_public_invoices_cannot_hide_missing_decisions_or_change_charges(self):
        data, rows = study()
        regular = [{k: str(v) for k, v in bill.items()} for bill in project(rows, data)["grouped"]]
        check_invoices(data, regular)
        check_invoices(data, regular[::-1])
        for patch in (dict(price="0"), dict(absent="1"), dict(rejected_price="1"),
                      dict(arm="off"), dict(operations="35"), dict(slot="1")):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                check_invoices(data, [dict(regular[0], **patch)]+regular[1:])
        with self.assertRaises(ValueError):
            check_invoices(data, regular[1:])

    def test_one_side_can_be_in_invoice_but_out_of_schedule_contrast(self):
        data, rows = study()
        rows[-1]["note"] = None
        data["profile"][-1].update(complete=5, joint=5, off_alone=1, off_alone_delivered=1,
                                   note_observed=5, note_delivered=5, note_best=3)
        data["joint_choices"]["best"]["best"] -= 1
        data["joint_choices"]["unobserved"]["best"] = 1
        record = project(rows, data)
        self.assertEqual(len(record["grouped"]), 32)
        self.assertEqual(sum(x["operations"] for x in record["grouped"]), 191*7)
        self.assertEqual(record["matched"]["both_schedules"]["cells"], 47)
        self.assertEqual(record["matched"]["both_open"]["cells"], 17)
        self.assertEqual(record["matched"]["price_decomposition"]["joint"]["price_difference"], 72)
        self.assertEqual([x["both_open"]["cells"] for x in record["by_history"]], [3]*5+[2])
        self.assertEqual([x["both_open"]["cells"] for x in record["leave_one_out"]], [14]*5+[15])

    def test_distinguish_rejected_actions_from_unsent(self):
        data, rows = study()
        rows[0]["off"] = dict(delivered=False, optimal=False, plan="invalid", price=28, old=False, regret=None)
        data["profile"][0].update(off_old=5, off_best=5, off_delivered=5, gain=1, joint=5)
        record = project(rows, data)
        self.assertEqual(record["grouped"][1]["rejected_price"], 28)
        self.assertEqual(record["grouped"][1]["operations"], 42)
        self.assertEqual(record["matched"]["by_group"]["stable_single"]["gains"], 1)

    def test_changed_floor_duplication_and_unregistered_target_fail(self):
        for patch in (dict(note=action(34)), dict(owner=5), dict(primary=True)):
            data, rows = study()
            rows[0].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                project(rows, data)

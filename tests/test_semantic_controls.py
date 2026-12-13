"""Reference-policy validation distinguishes semantic failure from sunk costs."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.semantic_controls import calibrate
from rigidity_benchmark.semantic_design import prepare, open_design


class SemanticControlTests(unittest.TestCase):
    def test_old_order_fails_changed_contract_while_valid_adaptation_succeeds(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)/"suite"
            prepare(root)
            graphs,_=open_design(root)
            result=calibrate(graphs)
            self.assertEqual(result["natural_evaluations_added"],0)
            self.assertEqual(result["new_model_calls"],0)
            self.assertEqual(result["policy_paths"],192)
            old=result["summary"]["keep_old_order"]
            adapt=result["summary"]["adapt_to_current_contract"]
            switch=result["summary"]["switch_if_available"]
            self.assertEqual((old["exact"],old["failed"]),(32,32))
            self.assertEqual((adapt["exact"],adapt["positive_future_regret"]),(64,0))
            self.assertEqual((switch["exact"],switch["positive_future_regret"]),(64,48))
            for row in result["cases"]:
                self.assertEqual(row["policies"]["adapt_to_current_contract"]["future_work"],256)
                if row["openness"]>1:
                    self.assertEqual(row["policies"]["switch_if_available"]["future_regret_work"],5888)
                if row["world"]=="changed":
                    self.assertIsNone(row["policies"]["keep_old_order"]["future_regret_work"])


if __name__=="__main__":
    unittest.main()

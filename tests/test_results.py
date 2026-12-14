import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from pair_contract import validate_pair
from summarize_results import summarize

class PairContract(unittest.TestCase):
    def setUp(self):
        self.row={'prompt_length':2,'chosen_input_ids':[1,2,3,4,5],
          'rejected_input_ids':[1,2,6,7,8,9],
          'chosen_score_mask':[0,0,1,1,1],'rejected_score_mask':[0,0,1,0,1,1]}
    def test_equal_scored_unequal_context(self):
        self.assertEqual(validate_pair(self.row)['scored_tokens'],3)
    def test_unequal_targets_rejected(self):
        self.row['rejected_score_mask'][-1]=0
        with self.assertRaises(ValueError):validate_pair(self.row)
    def test_different_prefix_rejected(self):
        self.row['rejected_input_ids'][0]=9
        with self.assertRaises(ValueError):validate_pair(self.row)
    def test_scored_prompt_rejected(self):
        self.row['chosen_score_mask'][0]=1
        with self.assertRaises(ValueError):validate_pair(self.row)

class EvaluationAccounting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=json.loads((ROOT/'results/tblite/records.json').read_text(encoding='utf-8'))['records']
        cls.summary=summarize(cls.rows)
    def test_timeout_positive_preserved(self):
        r=self.summary['SFT78']['rounds'][1]
        self.assertEqual(r['full'],4);self.assertEqual(r['timeout_full'],1)
    def test_no_score_distinct_from_zero(self):
        r=self.summary['Base']['rounds'][0]
        self.assertGreater(r['unscored'],0);self.assertGreater(r['zero_scored'],0)
    def test_missing_task_fails(self):
        with self.assertRaises(ValueError):summarize(self.rows[:-1])
    def test_reported_mean(self):
        self.assertAlmostEqual(self.summary['DPO57']['mean']['mean_score'],.0730485)

if __name__=='__main__':unittest.main()

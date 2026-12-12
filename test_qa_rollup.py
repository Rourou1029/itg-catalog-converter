import json
import tempfile
import unittest
from pathlib import Path

from qa_rollup import CATS, summarize


class RollupTests(unittest.TestCase):
    def test_partial_missing_and_cancelled(self):
        done,partial,cancelled,*others = CATS
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for cat,state in ((done,'finished'),(partial,'running')):
                folder=root/('catalog-'+cat)
                folder.mkdir()
                report={'categories':{cat:{'state':state,'tested':1}},'results':[{'category':cat}]}
                (folder/'results.json').write_text(json.dumps(report))
            report=summarize(root,{'diagnostic-'+done:'success','diagnostic-'+cancelled:'cancelled'})
        self.assertEqual(len(report['categories']),18)
        self.assertEqual(report['categories'][partial]['tested'],1)
        self.assertEqual(report['categories'][cancelled]['state'],'cancelled')
        self.assertTrue(all(report['categories'][cat]['state']=='missing' for cat in others))
        self.assertEqual(set(report['incomplete']),set(CATS)-{done})
        self.assertEqual(report['independent_acceptance'],'pending')

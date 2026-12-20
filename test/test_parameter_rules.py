import unittest
from copy import deepcopy

import numpy as np

from src.analysis.astra import PARAMETERS, rules
from src.analysis.strategies.registry import STRATEGY_REGISTRY
from src.analysis.factor_spec import reference_parameters


class ParametersTest(unittest.TestCase):
    def test_reference_factors_are_bound(self):
        refs = [s for k,s in STRATEGY_REGISTRY.items() if k.startswith('ref_')]
        self.assertEqual(len(refs),19)
        for s in refs:
            self.assertIsNot(s.defaults,s.params)
            self.assertTrue(reference_parameters(s)['条件'])
            self.assertTrue(s.score_field)

    def test_astra_repair_requires_contraction(self):
        f = {k:np.array([x,x]) for k,x in dict(r1=1,r3=0,r5=-1,r20=1,body=1,rel=2,
              short=1,breadth=.8,hot=3,density=.3,width=.5,premium=1,sigma=1,gap=1).items()}
        f.update(ratio=np.array([.99,1.01]), index=(True,False,True))
        params = deepcopy(PARAMETERS)
        mask,score = rules(f,params)['astra_repair'][3]
        self.assertEqual(mask.tolist(),[True,False])
        self.assertEqual(score.tolist(),[-3.,-3.])
        params['astra_repair']['A4']['条件']['量比<'] = None
        self.assertTrue(rules(f,params)['astra_repair'][3][0].all())
        self.assertEqual(PARAMETERS['astra_repair']['A4']['条件']['量比<'],1)


    def test_registered_versions_and_immutable_snapshots(self):
        import json
        from front.catalog import ARCHIVE
        from src.analysis.tiger import PARAMS, VERSION_KEYS
        from src.analysis.astra import SOURCES
        from src.analysis.research_signals import VARIANTS, active_versions
        from src.analysis.factor_spec import snapshot
        archive = json.loads(ARCHIVE.read_text())
        self.assertFalse((set(STRATEGY_REGISTRY) | set(SOURCES)) - set(archive))
        for key, version in active_versions(VARIANTS).items():
            self.assertTrue(any(version.tag in tags for tags in archive[key].values()))
        for tag, key in VERSION_KEYS.items():
            self.assertEqual(archive[key]['tiger-v3-20261221' if tag=='J3' else 'tiger-v2-20261220'][tag], PARAMS[tag])
        for k, versions in PARAMETERS.items():
            for tag, p in versions.items():
                actual=archive[k]['astra-a4-20261216'][tag]['筛选']
                self.assertEqual({field:actual[field] for field in p},p)
        sample={'tag':'P2','config':{'window':3},'style':'rank','cooldown':1}
        one=snapshot('bottom_volume_board',sample)
        one['排序']['评分规则']['形态']=0
        self.assertEqual(snapshot('bottom_volume_board',sample)['排序']['评分规则']['形态'],35)

import unittest
from copy import deepcopy

import numpy as np

from src.analysis.astra import PARAMETERS, rules
from src.analysis.strategies.registry import STRATEGY_REGISTRY
from run_reference_study import reference_parameters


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


from types import SimpleNamespace
import unittest

import numpy as np

from front.rotation import aggregate, industry_moves


class RotationTest(unittest.TestCase):
    def test_common_day_and_compound(self):
        calendar = ['2026-01-30', '2026-02-02', '2026-02-03', '2026-02-04']
        changes = {n: dict(zip(calendar[1:], [.10, -.10])) for n in 'ABCDE'}
        del changes['A'][calendar[1]]
        changes['B'][calendar[-1]] = .50
        result = aggregate(calendar, changes)
        self.assertEqual(result['as_of'], calendar[-2])
        self.assertEqual(result['monthly']['columns'][0]['n'], 4)
        self.assertEqual(result['monthly']['rows'][0],dict(name='B',cells=[[-1.,1]]))
        self.assertIsNone(result['daily']['rows'][0]['cells'][0])

    def test_use_previous_membership(self):
        calendar = ['2026-01-30', '2026-02-02']
        stocks = {'60000'+str(i):SimpleNamespace(dates=calendar, closes=[10,11], volumes=[1,1])
                  for i in range(5)}
        stocks['300000'] = SimpleNamespace(dates=calendar, closes=[10,1], volumes=[1,1])
        labels = np.array([[48]*5,[49]*5])
        result = industry_moves(stocks,calendar,labels)
        self.assertEqual(result['daily']['rows'],[dict(name='银行',cells=[[10.,1]])])
        stocks['600001'].volumes[-1]=0
        self.assertEqual(industry_moves(stocks,calendar,labels),{})


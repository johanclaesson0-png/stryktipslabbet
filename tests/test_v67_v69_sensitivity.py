import unittest,math,itertools
from scripts.v67_v69_sensitivity import worst_mass,exact,sensitivity,compare,mass
from scripts.analyze import optimize,evaluate_probability
class SensitivityTests(unittest.TestCase):
    def test_worst_mass_simplex(self):
        p=[.6,.25,.15]
        self.assertAlmostEqual(worst_mass(p,1,.05),.55)
        self.assertAlmostEqual(worst_mass(p,3,.05),.8)
        self.assertEqual(worst_mass(p,7,.05),1)
    def test_worst_mass_boundary(self):
        p=[.97,.02,.01]
        self.assertAlmostEqual(worst_mass(p,1,.05),.92)
        self.assertEqual(worst_mass(p,4,.05),0)
    def test_exact_matches_bruteforce(self):
        rows=[[.6,.25,.15],[.4,.35,.25],[.5,.3,.2]]
        radius=[.03,.05,.03]
        cost=6
        score,masks=exact(rows,cost,radius)[cost]
        best=max(math.prod(worst_mass(p,m,d) for p,m,d in zip(rows,ms,radius))
                 for ms in itertools.product(range(1,8),repeat=3) if math.prod(m.bit_count() for m in ms)==cost)
        self.assertAlmostEqual(math.exp(score),best)
        self.assertEqual(math.prod(m.bit_count() for m in masks),cost)
    def test_sensitivity_no_change_with_large_gap(self):
        rows=[[.8,.12,.08]]*13
        cost,m=optimize(rows,1)
        self.assertTrue(all(x["first_grid_pp"] is None for x in sensitivity(rows,cost,m)))
    def test_sensitivity_near_tie(self):
        rows=[[.51,.49-.01,.01]]+[[.8,.12,.08]]*12
        cost,m=optimize(rows,1)
        self.assertEqual(sensitivity(rows,cost,m)[0]["first_grid_pp"],2)
    def test_compare_equal_cost_and_no_outcome_leakage(self):
        base={"matches":[{"p":[.55,.25,.20]} for _ in range(13)]}
        audit={"rows":[{"number":i,"gaps":["missing"] if i%2 else []} for i in range(1,14)]}
        o={"outcome":"1"*13,"payouts":{"10":1,"11":2,"12":3,"13":4}}
        a=compare(base,o,audit);b=compare(base,{**o,"outcome":"2"*13},audit)
        for budget,x in a.items():
            for k,v in x["strategies"].items():
                self.assertEqual(v["cost"],x["cost"])
                self.assertEqual(v["changed_matches"],b[budget]["strategies"][k]["changed_matches"])
                self.assertEqual(v["nominal_p13"],b[budget]["strategies"][k]["nominal_p13"])
                self.assertGreaterEqual(v["stress_p13"]+1e-12,v["nominal_system_stress_p13"])

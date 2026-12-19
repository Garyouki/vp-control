import unittest
from vpcontrol import Check, CommitGate, Plan, Trial
from vpcontrol._risk import cluster_risk_ucb

a, b = Check("a", "order", 1), Check("b", "ledger", 2)
plan = Plan("ab", (a, b))
rows = [Trial(str(i), str(i // 2), i % 2 == 0, {"a": True, "b": i % 2 == 0})
        for i in range(100)]


class GateTests(unittest.TestCase):
    def test_accept(self):
        self.assertTrue(plan.run("x", lambda *_: True, max_cost=3).approved)

    def test_budget(self):
        d = plan.run("x", None, max_cost=2)
        self.assertEqual((d.cost, d.reason), (0, "over_budget"))

    def test_lineage(self):
        p = Plan("shared", (a, Check("copy", "order", 1)))
        self.assertEqual(p.run("x", None, max_cost=5).reason, "shared_evidence")

    def test_veto(self):
        d = plan.run("x", lambda *_: False, max_cost=3)
        self.assertEqual((d.outcome, d.cost, len(d.trace)), ("block", 1, 1))

    def test_unknown(self):
        for value in (1, "yes", None):
            self.assertEqual(plan.run("x", lambda *_: value, max_cost=3).outcome, "defer")

    def test_error(self):
        self.assertEqual(plan.run("x", lambda *_: 1/0, max_cost=3).reason, "verifier_error")

    def test_replay(self):
        bad = Plan("weak", (a, Check("c", "third", 1)))
        gate, reports = CommitGate.fit([bad, plan], rows, risk_budget=.05, max_cost=3)
        self.assertEqual(gate.plan, plan)
        self.assertEqual(reports[0].safe_coverage, 0)
        self.assertAlmostEqual(reports[1].upper, .03699, places=4)

    def test_tight_budget(self):
        gate, _ = CommitGate.fit([plan], rows, risk_budget=.01, max_cost=3)
        self.assertEqual(gate.evaluate("x", None).outcome, "defer")

    def test_cost_tiebreak(self):
        other = Plan("ba", (b, a))
        gate, _ = CommitGate.fit([plan, other], rows, risk_budget=.05, max_cost=3)
        self.assertEqual(gate.plan, other)

    def test_invalid(self):
        for v in (float("nan"), -1, True):
            with self.assertRaises(ValueError):
                Check("v", "s", v)
        with self.assertRaises(ValueError):
            CommitGate.fit([plan], rows + rows, risk_budget=.05, max_cost=3)

    def test_clusters(self):
        _, n, p = cluster_risk_ucb({"a": [1, 1], "b": [0, 0]})
        self.assertEqual((n, p), (2, .5))

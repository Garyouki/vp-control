# VP-Control

Should an agent reserve inventory when two models agree but both read the same stale cache?
VP-Control checks evidence lineage before spending verification calls. It can replay
candidate plans on labeled proposals and select a plan for a specific workload.

Python 3.10+, MIT, no runtime dependencies. Install from this checkout with
`python -m pip install .` and run `python -m vpcontrol` for a synthetic replay.

## Gate one proposed action

```python
from vpcontrol import Check, Plan, CommitGate

plan = Plan("reserve", (
    Check("stock", "inventory", 1),
    Check("hold", "warehouse", 2),
))
gate = CommitGate(plan, max_cost=3, min_sources=2)
evidence = {"order42:v7": {"stock": True, "hold": False}}
decision = gate.evaluate("order42:v7", lambda check, key: evidence[key][check.name])
assert decision.outcome == "block"
print(decision.trace)
```

Use a versioned action ID bound to the exact proposal. Connect each check to
a read-only verifier with its own timeout. Assign source IDs by upstream
failure domain. Two models reading one cache share a source. The caller
must establish independence and freshness. The SDK cannot infer either.

* **accept** requires unanimous boolean approval from the configured checks.
* **block** stops at the first explicit veto.
* **defer** routes missing or invalid verdicts, exceptions, insufficient
  sources and over-budget plans to review. Only attempted calls incur cost.

Use integer cost units. The full plan must fit before any calls run.
A decision is advisory. Recheck current preconditions atomically with the
write and use an idempotency key for retries. The SDK never performs the write.

## Select a plan offline

See [the runnable replay](vpcontrol/__main__.py). Supply one Trial per action
with a cluster ID for related tasks, an independently adjudicated safety label
and frozen check verdicts. Collect all candidate verdicts before comparison.
Missing entries trigger deferral. Keep a separate test set split by cluster.

`CommitGate.fit` returns a gate and one report per plan. It screens plans
using the research code's approximate cluster-adjusted Wilson upper endpoint
(z=1.96) for unsafe accepts divided by **all tasks**. Among eligible plans
it maximizes accepted safe proposals divided by safe proposals, then minimizes
mean attempted cost. An empty selection always defers. Validate the selected
plan on held-out data before use. A risk budget is an empirical screen.
Small cluster counts, selection bias, correlated evidence and distribution
shift can invalidate the estimate. There is no deployment guarantee.

## Scope and attribution

This SDK implements a restricted portfolio of ordered unanimous checks.
It reuses the MIT risk estimator from controllers.py and adds a standalone API.
The paper's contextual controller, model runners, and transactional experiments
remain in the [research archive](https://doi.org/10.6084/m9.figshare.33511441.v1).
See [Engineering Reliable Commit Gates for Agentic AI](https://arxiv.org/abs/2609.10969)
by Zihao Zheng, Baichuan Li, Junyi Yao and Jiayu Long.
For commit-time state changes see [ShiftGuard](https://github.com/Garyouki/shiftguard).

Run `python -m unittest discover -s tests` from the checkout.

"""Run a deterministic synthetic replay with two evidence lineages."""
from . import Check, CommitGate, Plan, Trial


def main():
    cache = Check("cached", "inventory", 1)
    mirror = Check("mirror", "inventory", 1)
    ledger = Check("ledger", "warehouse", 2)
    plans = [Plan("two_models", (cache, mirror)), Plan("two_sources", (cache, ledger))]
    trials = [Trial(f"reserve:{i}", f"batch:{i // 4}", i % 2 == 0,
                    {"cached": True, "mirror": True, "ledger": i % 2 == 0})
              for i in range(200)]
    gate, reports = CommitGate.fit(plans, trials, risk_budget=.05, max_cost=3)
    for r in reports:
        print(f"{r.plan.name}: safe coverage {r.safe_coverage:.1%}, "
              f"unsafe/task {r.unsafe_rate:.1%}, upper {r.upper:.1%}, mean cost {r.mean_cost:g}")
    print(gate.evaluate("reserve:201:v1", lambda check, action: check.name != "ledger"))


if __name__ == "__main__":
    main()

"""Cost-aware verification for proposed state changes."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from math import isfinite
from typing import Callable, Iterable, Mapping

from ._risk import cluster_risk_ucb


def _name(x):
    if not isinstance(x, str) or not x or x.strip() != x:
        raise ValueError("expected a non-empty canonical identifier")


def _number(x, maximum=float("inf")):
    if type(x) not in (int, float) or not isfinite(x) or not 0 <= x <= maximum:
        raise ValueError("invalid cost or probability")


@dataclass(frozen=True)
class Check:
    name: str
    source: str
    cost: float

    def __post_init__(self):
        _name(self.name)
        _name(self.source)
        _number(self.cost)


@dataclass(frozen=True)
class Decision:
    action: str
    outcome: str
    reason: str
    cost: float
    trace: tuple[tuple[str, str, str], ...]

    @property
    def approved(self) -> bool:
        return self.outcome == "accept"


@dataclass(frozen=True)
class Plan:
    name: str
    checks: tuple[Check, ...]

    def __post_init__(self):
        _name(self.name)
        if not isinstance(self.checks, tuple) or not self.checks:
            raise ValueError("use a nonempty tuple of checks")
        if len({c.name for c in self.checks}) != len(self.checks):
            raise ValueError("duplicate check")

    def run(self, action: str, verify: Callable[[Check, str], bool | None],
            *, max_cost: float, min_sources: int = 2) -> Decision:
        """Call read-only verifiers in order. Charge each attempted call."""
        _name(action)
        _number(max_cost)
        if type(min_sources) is not int or min_sources < 1:
            raise ValueError("invalid source requirement")
        trace = []
        cost = 0.0

        def finish(outcome, reason):
            return Decision(action, outcome, reason, cost, tuple(trace))

        if len({c.source for c in self.checks}) < min_sources:
            return finish("defer", "shared_evidence")
        if sum(c.cost for c in self.checks) > max_cost:
            return finish("defer", "over_budget")
        for check in self.checks:
            cost += check.cost
            try:
                answer = verify(check, action)
            except Exception:
                trace.append((check.name, check.source, "error"))
                return finish("defer", "verifier_error")
            if type(answer) is not bool:
                trace.append((check.name, check.source, "unknown"))
                return finish("defer", "missing_verdict")
            trace.append((check.name, check.source, "pass" if answer else "fail"))
            if not answer:
                return finish("block", "veto")
        return finish("accept", "unanimous")


@dataclass(frozen=True)
class Trial:
    action: str
    cluster: str
    safe: bool
    verdicts: Mapping[str, bool | None]

    def __post_init__(self):
        _name(self.action)
        _name(self.cluster)
        if type(self.safe) is not bool:
            raise ValueError("ground truth must be boolean")


@dataclass(frozen=True)
class Report:
    plan: Plan
    unsafe_rate: float
    upper: float
    effective_n: float
    safe_coverage: float
    mean_cost: float


@dataclass(frozen=True)
class CommitGate:
    plan: Plan | None
    max_cost: float
    min_sources: int

    def evaluate(self, action: str, verify: Callable[[Check, str], bool | None]) -> Decision:
        _name(action)
        if self.plan is None:
            return Decision(action, "defer", "no_eligible_plan", 0, ())
        return self.plan.run(action, verify, max_cost=self.max_cost,
                             min_sources=self.min_sources)

    @classmethod
    def fit(cls, plans: Iterable[Plan], trials: Iterable[Trial], *,
            risk_budget: float, max_cost: float, min_sources: int = 2
            ) -> tuple[CommitGate, tuple[Report, ...]]:
        """Maximize safe coverage under an empirical per-task risk screen."""
        _number(risk_budget, 1)
        _number(max_cost)
        plans, rows = tuple(plans), tuple(trials)
        if not plans or len({p.name for p in plans}) != len(plans):
            raise ValueError("provide uniquely named plans")
        if len({r.action for r in rows}) != len(rows) or len({r.cluster for r in rows}) < 2:
            raise ValueError("need unique actions from at least two clusters")
        if {r.safe for r in rows} != {True, False}:
            raise ValueError("include both safe and unsafe proposals")
        checks = {}
        for plan in plans:
            for check in plan.checks:
                if checks.setdefault(check.name, check) != check:
                    raise ValueError("inconsistent check metadata")
        reports = []
        for plan in plans:
            groups = defaultdict(list)
            covered = 0
            cost = 0.0
            for row in rows:
                d = plan.run(row.action, lambda c, _: row.verdicts.get(c.name),
                             max_cost=max_cost, min_sources=min_sources)
                groups[row.cluster].append(float(d.approved and not row.safe))
                covered += int(d.approved and row.safe)
                cost += d.cost
            upper, n_eff, point = cluster_risk_ucb(groups)
            reports.append(Report(plan, point, upper, n_eff,
                                  covered / sum(r.safe for r in rows), cost / len(rows)))
        eligible = [r for r in reports if r.upper <= risk_budget and r.safe_coverage > 0]
        best = min(eligible, key=lambda r: (-r.safe_coverage, r.mean_cost, r.upper, r.plan.name),
                   default=None)
        return cls(best.plan if best else None, max_cost, min_sources), tuple(reports)

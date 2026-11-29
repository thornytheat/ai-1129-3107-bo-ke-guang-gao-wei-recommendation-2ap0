"""撤档改签的业务契约。

改签清单（rebooking list）回答：投放单里已占位的档位临播撤档后，用哪些仍可投放的
档位补位、各付多少钱、还剩多少节奏余款。清单同时冻结自身依据的上游证据指纹，
以便未确认清单在档期/竞品更新后失效重算，已确认清单不被迟到记录改写。
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class WithdrawalLine:
    """一条撤档处理回执。"""

    key: str
    title: str
    group: str
    booked: bool
    deliverable: bool
    lead_hours: float
    near_air: bool
    charge_cents: int
    expected_reach: int
    cancellation_fee_cents: int
    reason: str

    @property
    def released_cents(self) -> int:
        return self.charge_cents if self.booked else 0

    def as_receipt(self):
        return {'id': self.key, 'title': self.title, 'group': self.group, 'booked': self.booked,
                'deliverable': self.deliverable, 'lead_hours': round(self.lead_hours, 3), 'near_air': self.near_air,
                'charge_cents': self.charge_cents, 'released_cents': self.released_cents,
                'expected_reach': self.expected_reach, 'cancellation_fee_cents': self.cancellation_fee_cents,
                'reason': self.reason}


@dataclass(frozen=True, slots=True)
class ReplacementLine:
    """一条补位回执。"""

    key: str
    title: str
    group: str
    revision: int
    charge_cents: int
    expected_reach: int
    evidence: dict[str, Any] = field(default_factory=dict)

    def as_receipt(self, order: int):
        return {'id': self.key, 'title': self.title, 'group': self.group, 'revision': self.revision,
                'rank': order, 'charge_cents': self.charge_cents, 'expected_reach': self.expected_reach,
                'evidence': self.evidence}


@dataclass(frozen=True, slots=True)
class RebookingPlan:
    fingerprint: str
    state: str
    status: str
    plan_id: str
    as_of: str
    cancellations: tuple[WithdrawalLine, ...]
    replacements: tuple[ReplacementLine, ...]
    retained: tuple[str, ...]
    original_remaining_cents: int
    released_cents: int
    pacing_remaining_cents: int
    cancellation_total_cents: int
    replacement_total_cents: int
    replacement_budget_cents: int
    target_reach: int
    recovered_reach: int
    shortfall_reach: int
    confirmed: bool = False
    confirmed_at: str | None = None
    replay: bool = False
    notes: tuple[str, ...] = ()

    @property
    def changed(self) -> bool:
        return self.state == 'recomputed'

    def snapshot(self):
        """可长期保存的清单快照，用于已确认清单的回放。"""
        return {'plan_id': self.plan_id, 'fingerprint': self.fingerprint, 'as_of': self.as_of,
                'cancellations': [line.as_receipt() for line in self.cancellations],
                'replacements': [line.as_receipt(i) for i, line in enumerate(self.replacements, 1)],
                'retained': list(self.retained),
                'original_remaining_cents': self.original_remaining_cents,
                'released_cents': self.released_cents,
                'pacing_remaining_cents': self.pacing_remaining_cents,
                'cancellation_total_cents': self.cancellation_total_cents,
                'replacement_total_cents': self.replacement_total_cents,
                'replacement_budget_cents': self.replacement_budget_cents,
                'target_reach': self.target_reach, 'recovered_reach': self.recovered_reach,
                'shortfall_reach': self.shortfall_reach}

    def as_receipt(self):
        receipt = self.snapshot()
        receipt.update(state=self.state, status=self.status, confirmed=self.confirmed,
                       confirmed_at=self.confirmed_at, replay=self.replay, notes=list(self.notes),
                       confirmation={'fingerprint': self.fingerprint, 'confirmed': self.confirmed,
                                     'confirmed_at': self.confirmed_at})
        return receipt

"""Core reservation ledger. Stdlib only, thread-safe, Decimal money."""
from __future__ import annotations
import logging, threading, time, uuid
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import Enum
log=logging.getLogger("agentspend_guard")
def D(v):
    try: return Decimal(str(v))
    except (InvalidOperation,ValueError) as e: raise ValueError(f"invalid amount: {v!r}") from e
class BudgetExceeded(Exception):
    def __init__(self,reason,requested,remaining):
        super().__init__(f"{reason}: requested {requested}, remaining {remaining}")
        self.reason,self.requested,self.remaining=reason,requested,remaining
class Status(str,Enum):
    RESERVED="reserved"; COMMITTED="committed"; RELEASED="released"; EXPIRED="expired"
@dataclass(frozen=True)
class Budget:
    max_cost: Decimal; max_tokens: int|None=None; max_seconds: float|None=None; currency: str="USD"
    def __post_init__(self):
        object.__setattr__(self,"max_cost",D(self.max_cost))
        if self.max_cost<0: raise ValueError("max_cost must be >= 0")
        if self.max_tokens is not None and self.max_tokens<0: raise ValueError("max_tokens must be >= 0")
@dataclass
class Reservation:
    id: str; label: str; cost: Decimal; tokens: int; parent_id: str|None
    status: Status=Status.RESERVED; actual_cost: Decimal|None=None; actual_tokens: int|None=None
    created_at: float=field(default_factory=time.monotonic); expires_at: float|None=None
    def to_dict(self):
        return {"id":self.id,"label":self.label,"cost":str(self.cost),"tokens":self.tokens,
        "parent_id":self.parent_id,"status":self.status.value,
        "actual_cost":str(self.actual_cost) if self.actual_cost is not None else None,
        "actual_tokens":self.actual_tokens}
class Ledger:
    """Append-only event log for audit/replay."""
    def __init__(self): self.events=[]
    def record(self,kind,res):
        e={"kind":kind,"reservation":res.to_dict(),"at":time.time()}; self.events.append(e)
        log.info("ledger %s %s cost=%s",kind,res.label,res.cost); return e
class SpendGuard:
    """Reserve estimated cost BEFORE dispatching a model/tool/child-agent call.

    Unlike loop budgets that meter after a pass, a reservation that would
    exceed the budget is rejected before the paid call ever runs. Child
    reservations draw from the same pool, so sub-agents cannot overspend
    the parent allowance. Commit with actuals to refund the difference.
    """
    def __init__(self,budget: Budget, clock=time.monotonic):
        self.budget=budget; self._clock=clock; self._start=clock()
        self._lock=threading.RLock(); self._res={}; self.ledger=Ledger()
    # -- accounting helpers (call under lock)
    def _expire_locked(self):
        now=self._clock()
        for r in self._res.values():
            if r.status==Status.RESERVED and r.expires_at is not None and now>=r.expires_at:
                r.status=Status.EXPIRED; self.ledger.record("expired",r)
    def _used_locked(self):
        cost=Decimal("0"); tokens=0
        for r in self._res.values():
            if r.status==Status.RESERVED: cost+=r.cost; tokens+=r.tokens
            elif r.status==Status.COMMITTED:
                cost+=r.actual_cost if r.actual_cost is not None else r.cost
                tokens+=r.actual_tokens if r.actual_tokens is not None else r.tokens
        return cost,tokens
    def snapshot(self):
        with self._lock:
            self._expire_locked(); cost,tokens=self._used_locked()
            elapsed=self._clock()-self._start
            return {"currency":self.budget.currency,"max_cost":str(self.budget.max_cost),
             "used_cost":str(cost),"remaining_cost":str(self.budget.max_cost-cost),
             "max_tokens":self.budget.max_tokens,"used_tokens":tokens,
             "remaining_tokens":(self.budget.max_tokens-tokens) if self.budget.max_tokens is not None else None,
             "elapsed_seconds":round(elapsed,3),
             "remaining_seconds":(round(self.budget.max_seconds-elapsed,3) if self.budget.max_seconds else None),
             "reservations":[r.to_dict() for r in self._res.values()]}
    def reserve(self,label,cost,tokens=0,parent_id=None,ttl_seconds=None):
        cost=D(cost)
        if cost<0 or tokens<0: raise ValueError("cost/tokens must be >= 0")
        with self._lock:
            self._expire_locked()
            if self.budget.max_seconds is not None and self._clock()-self._start>=self.budget.max_seconds:
                raise BudgetExceeded("time_budget_exceeded",cost,Decimal("0"))
            used,used_tok=self._used_locked()
            if used+cost>self.budget.max_cost:
                raise BudgetExceeded("cost_budget_exceeded",cost,self.budget.max_cost-used)
            if self.budget.max_tokens is not None and used_tok+tokens>self.budget.max_tokens:
                raise BudgetExceeded("token_budget_exceeded",tokens,self.budget.max_tokens-used_tok)
            r=Reservation(uuid.uuid4().hex[:12],label,cost,int(tokens),parent_id,
                expires_at=(self._clock()+ttl_seconds) if ttl_seconds else None)
            self._res[r.id]=r; self.ledger.record("reserved",r); return r
    def commit(self,reservation_id,actual_cost=None,actual_tokens=None):
        with self._lock:
            r=self._get(reservation_id)
            if r.status!=Status.RESERVED: raise ValueError(f"cannot commit {r.status.value} reservation")
            r.actual_cost=D(actual_cost) if actual_cost is not None else r.cost
            r.actual_tokens=int(actual_tokens) if actual_tokens is not None else r.tokens
            if r.actual_cost<0 or r.actual_tokens<0: raise ValueError("actuals must be >= 0")
            r.status=Status.COMMITTED; self.ledger.record("committed",r); return r
    def release(self,reservation_id):
        with self._lock:
            r=self._get(reservation_id)
            if r.status!=Status.RESERVED: raise ValueError(f"cannot release {r.status.value} reservation")
            r.status=Status.RELEASED; self.ledger.record("released",r); return r
    def _get(self,rid):
        if rid not in self._res: raise KeyError(f"unknown reservation {rid}")
        return self._res[rid]
    def guard(self,label,estimated_cost,estimated_tokens=0,parent_id=None):
        """Context manager: reserve -> run -> commit/release on error.
        Usage: with guard.guard("tool:search", "0.05") as r: ...; r.actual_cost=..."""
        outer=self
        class _Ctx:
            def __enter__(self_):
                self_.res=outer.reserve(label,estimated_cost,estimated_tokens,parent_id); return self_.res
            def __exit__(self_,exc, *_):
                if exc: outer.release(self_.res.id)
                else: outer.commit(self_.res.id,self_.res.actual_cost,self_.res.actual_tokens)
                return False
        return _Ctx()
    def status_message(self):
        s=self.snapshot()
        return (f"Budget: cost {s['used_cost']} / {s['max_cost']} {s['currency']}; "
                f"tokens {s['used_tokens']} / {s['max_tokens']}; elapsed {s['elapsed_seconds']}s")

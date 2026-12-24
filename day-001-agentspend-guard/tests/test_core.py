import pytest
from decimal import Decimal
from agentspend_guard import Budget, BudgetExceeded, SpendGuard
def test_reserve_commit_refunds_difference():
    g=SpendGuard(Budget(max_cost="1.00")); r=g.reserve("tool","0.80")
    g.commit(r.id,actual_cost="0.30")
    assert g.snapshot()["remaining_cost"]=="0.70"
def test_expensive_call_blocked_before_dispatch():
    g=SpendGuard(Budget(max_cost="1.00")); g.reserve("a","0.60")
    with pytest.raises(BudgetExceeded) as e: g.reserve("paid_api","0.80")
    assert e.value.reason=="cost_budget_exceeded" and e.value.remaining==Decimal("0.40")
def test_child_draws_from_parent_pool():
    g=SpendGuard(Budget(max_cost="1.00")); p=g.reserve("parent","0.50")
    with pytest.raises(BudgetExceeded): g.reserve("child","0.60",parent_id=p.id)
def test_token_and_time_budgets():
    g=SpendGuard(Budget(max_cost="10",max_tokens=100))
    with pytest.raises(BudgetExceeded): g.reserve("llm","0.01",tokens=101)
    t=[0.0]; g2=SpendGuard(Budget(max_cost="10",max_seconds=5),clock=lambda:t[0]); t[0]=10
    with pytest.raises(BudgetExceeded): g2.reserve("late","0.01")
def test_release_and_expiry_free_budget():
    g=SpendGuard(Budget(max_cost="1.00")); r=g.reserve("x","0.90"); g.release(r.id)
    assert g.snapshot()["remaining_cost"]=="1.00"
    t=[0.0]; g2=SpendGuard(Budget(max_cost="1.00"),clock=lambda:t[0])
    g2.reserve("y","0.90",ttl_seconds=5); t[0]=6
    assert g2.snapshot()["remaining_cost"]=="1.00"
def test_guard_context_manager_releases_on_error():
    g=SpendGuard(Budget(max_cost="1.00"))
    with pytest.raises(RuntimeError):
        with g.guard("boom","0.90"): raise RuntimeError("tool failed")
    assert g.snapshot()["remaining_cost"]=="1.00"
def test_invalid_amounts():
    with pytest.raises(ValueError): Budget(max_cost="-1")
    g=SpendGuard(Budget(max_cost="1"))
    with pytest.raises(ValueError): g.reserve("x","not-money")

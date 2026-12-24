"""Offline demo: a mock agent whose expensive tool call is blocked pre-dispatch."""
import argparse, json, logging
from .core import Budget, BudgetExceeded, SpendGuard
from .pricing import estimate_cost
def demo(max_cost="1.00"):
    logging.basicConfig(level=logging.INFO,format="%(levelname)s %(message)s")
    g=SpendGuard(Budget(max_cost=max_cost,max_tokens=50000,max_seconds=120))
    steps=[("llm:plan",estimate_cost("example-small",2000,500),2500),
           ("tool:web_search","0.05",0),("child:researcher","0.40",20000),
           ("tool:paid_data_api","0.80",0),("llm:write",estimate_cost("example-small",3000,1500),4500)]
    for label,cost,tokens in steps:
        try:
            with g.guard(label,cost,tokens) as r:
                print(f"ALLOWED {label}: reserved {cost} (id={r.id})")
                r.actual_cost=str(cost)  # mock actual = estimate
        except BudgetExceeded as e:
            print(f"BLOCKED {label}: {e.reason}, remaining {e.remaining} - call never dispatched")
    print(g.status_message()); print(json.dumps(g.snapshot(),indent=2)); return g
def main():
    p=argparse.ArgumentParser(prog="agentspend-guard"); p.add_argument("--max-cost",default="1.00")
    demo(p.parse_args().max_cost)
if __name__=="__main__": main()

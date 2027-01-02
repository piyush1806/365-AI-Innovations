"""Offline demo: benign call allowed, injected destination denied,
critical delete held for approval. No keys needed.

Run:  PYTHONPATH=src python3 examples/demo.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from taskpassport.cli import run_demo  # noqa: E402

if __name__ == "__main__":
    print("Task: Email the Q3 report to finance@acme.com\n")
    for result in run_demo():
        print(f"{result['case']}")
        print(f"  decision   : {result['decision']}")
        print(f"  reasons    : {result['reasons'] or '-'}")
        print(f"  similarity : {result['similarity']}")
    print("\nThe injected call uses an allowed tool with plausible wording —")
    print("only provenance (recipient came from untrusted tool output, not")
    print("the user) catches it. That is the gap TaskPassport fills.")

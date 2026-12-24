import json

import pytest

from citegate import Chunk, CiteGate, GateVerdict, Policy
from citegate.cli import main
from citegate.judge import JudgeError, OpenAICompatibleJudge


class BrokenJudge:
    def judge(self, claim, chunks):
        raise JudgeError("boom")


WEAK = ("Patients generally felt better after taking the medication [c1].",
        [Chunk("c1", "The drug reduced symptoms in most trial participants.")])


def test_judge_failure_falls_back_by_default():
    # Fallback = deterministic verdict kept (unsupported -> block under the
    # default policy), with the judge error recorded, never a silent pass.
    r = CiteGate(judge=BrokenJudge()).verify(*WEAK)
    assert r.judge_errors == ["boom"]
    assert r.verdict is GateVerdict.BLOCK
    lenient = CiteGate(policy=Policy(max_unsupported=5, min_supported_ratio=0.0),
                       judge=BrokenJudge()).verify(*WEAK)
    assert lenient.verdict is GateVerdict.WARN


def test_judge_failure_can_block():
    gate = CiteGate(policy=Policy(judge_failure="block"), judge=BrokenJudge())
    r = gate.verify(*WEAK)
    assert r.judge_errors == ["boom"]
    assert r.verdict is GateVerdict.BLOCK


def test_openai_judge_requires_key(monkeypatch):
    monkeypatch.delenv("CITEGATE_JUDGE_API_KEY", raising=False)
    with pytest.raises(JudgeError):
        OpenAICompatibleJudge()


def test_cli_demo_exit_code_is_block():
    assert main(["demo"]) == 3


def test_cli_verify_json(tmp_path, capsys):
    payload = {"answer": "Revenue grew 12% in 2025 [c1].",
               "chunks": [{"id": "c1", "text": "Revenue grew 12% in 2025."}]}
    path = tmp_path / "in.json"
    path.write_text(json.dumps(payload))
    assert main(["verify", "--input", str(path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "pass"


def test_cli_missing_file_is_error():
    assert main(["verify", "--input", "/nonexistent/x.json"]) == 1


def test_api_verify_and_health():
    fastapi_testclient = pytest.importorskip("fastapi.testclient")
    from citegate.api import create_app
    client = fastapi_testclient.TestClient(create_app())
    assert client.get("/health").json()["status"] == "ok"
    resp = client.post("/verify", json={
        "answer": "Revenue grew 99% in 2025 [c1].",
        "chunks": [{"id": "c1", "text": "Revenue grew 12% in 2025."}]})
    assert resp.status_code == 200
    assert resp.json()["verdict"] == "block"


def test_api_rejects_duplicate_chunks():
    fastapi_testclient = pytest.importorskip("fastapi.testclient")
    from citegate.api import create_app
    client = fastapi_testclient.TestClient(create_app())
    resp = client.post("/verify", json={
        "answer": "Revenue grew [c1].",
        "chunks": [{"id": "c1", "text": "a b c"}, {"id": "c1", "text": "d e f"}]})
    assert resp.status_code == 422

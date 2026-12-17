import importlib.util
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("evaluate", Path(__file__).resolve().parents[1] / "scripts" / "evaluate.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def test_metric_helpers():
    y = np.array([1, 1, 0, 0, 0, 1])
    p = np.array([1, 0, 0, 1, 0, 1])
    c = ev.confusion(y, p)
    assert c == {"tp": 2, "fp": 1, "tn": 2, "fn": 1}
    m = ev.prf(c)
    assert round(m["precision"], 3) == 0.667 and round(m["recall"], 3) == 0.667 and round(m["fpr"], 3) == 0.333


def test_evaluation_is_reproducible(tmp_path):
    import json, sys
    outs = []
    for i in range(2):
        d = tmp_path / str(i)
        sys.argv = ["evaluate.py", "--out", str(d)]
        ev.main()
        outs.append(json.loads((d / "evaluation_results.json").read_text()))
    assert outs[0] == outs[1]
    cfg = outs[0]["config"]
    assert cfg["split"]["train"] + cfg["split"]["validation"] + cfg["split"]["test"] == cfg["total_transactions"]
    assert {s["name"] for s in outs[0]["systems"]} >= {"Static rule baseline", "Isolation Forest only", "Rules only (transparent)", "Hybrid >= 30 (Medium+)"}

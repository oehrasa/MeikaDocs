"""Detector simulation matrix: fonts, shading, border, size, colour and output runs.
Prints a per-class precision/recall table and measures the output-run rule on vs off."""
import math

import corpus
from meikadocs.engine import document as engine


def _wilson(k, n, z=1.96):
    """95% Wilson interval for k successes in n (better than the normal approximation when n is small)."""
    if n == 0:
        return 1.0, 1.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _members(data):
    return set(engine.detect_code_block_ranges(data)[2])


def test_matrix_precision_recall_by_class(capsys):
    rows = {}
    for name, data, truth in corpus.matrix_cases():
        cls = name.split("/")[0]
        det = _members(data)
        r = rows.setdefault(cls, {"docs": 0, "tp": 0, "fp": 0, "fn": 0})
        r["docs"] += 1
        r["tp"] += len(det & truth)
        r["fp"] += len(det - truth)
        r["fn"] += len(truth - det)
    lines = ["class            docs   TP   FP   FN  precision (95% CI)     recall"]
    tp = fp = fn = 0
    for cls, r in sorted(rows.items()):
        tp, fp, fn = tp + r["tp"], fp + r["fp"], fn + r["fn"]
        p = r["tp"] / (r["tp"] + r["fp"]) if r["tp"] + r["fp"] else 1.0
        rec = r["tp"] / (r["tp"] + r["fn"]) if r["tp"] + r["fn"] else 1.0
        lo, hi = _wilson(r["tp"], r["tp"] + r["fp"])
        lines.append("%-14s %4d %4d %4d %4d  %.3f (%.3f-%.3f)  %.3f"
                     % (cls, r["docs"], r["tp"], r["fp"], r["fn"], p, lo, hi, rec))
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    lines.append("TOTAL P=%.3f R=%.3f" % (precision, recall))
    with capsys.disabled():
        print("\n" + "\n".join(lines))
    assert precision >= 0.9, lines
    assert recall >= 0.9, lines


def test_output_rule_promotions_are_true_code(monkeypatch, capsys):
    """Every paragraph the output-run rule adds must be labelled code (no new false positives)."""
    rows = {}
    for name, data, truth in corpus.matrix_cases():
        cls = name.split("/")[0]
        on = _members(data)
        with monkeypatch.context() as ctx:
            ctx.setattr(engine, "_promote_output_runs", lambda *a, **k: None)
            off = _members(data)
        added = on - off
        r = rows.setdefault(cls, {"added": 0, "good": 0})
        r["added"] += len(added)
        r["good"] += len(added & truth)
    lines = ["class          promoted  true-code  precision"]
    for cls, r in sorted(rows.items()):
        p = r["good"] / r["added"] if r["added"] else 1.0
        lines.append("%-14s %8d %10d  %.3f" % (cls, r["added"], r["good"], p))
    with capsys.disabled():
        print("\n" + "\n".join(lines))
    for cls, r in rows.items():
        assert r["good"] == r["added"], (cls, r)

"""Quality: compare AI output against the hand-labeled answer key (data/labels.csv)."""
from collections import Counter, defaultdict

import pandas as pd


def evaluate(records: list, findings: pd.DataFrame, labels: pd.DataFrame) -> dict:
    lab = labels.set_index("source_id")
    rec = {r["source_id"]: r for r in records}
    common = [s for s in lab.index if s in rec]

    # 1) Classification accuracy + confusion
    correct = sum(1 for s in common if rec[s].get("classification") == lab.loc[s, "expected_class"])
    confusion = Counter((lab.loc[s, "expected_class"], rec[s].get("classification") or "none") for s in common)

    # 2) Map each predicted gap to the true gap it mostly contains (majority vote over items)
    true_sets = {s: set(filter(None, lab.loc[s, "expected_gaps"].split("|"))) for s in common}
    pred_sets = defaultdict(set)
    if not findings.empty:
        for s, g in zip(findings["source_id"], findings["gap_id"]):
            pred_sets[s].add(g)
    votes = defaultdict(Counter)
    for s, gs in pred_sets.items():
        for g in gs:
            for tg in true_sets.get(s, {"(none)"}) or {"(none)"}:
                votes[g][tg] += 1
    mapping = {g: c.most_common(1)[0][0] for g, c in votes.items()}

    # 3) Item-level gap detection precision / recall on (item, true gap) pairs
    tp = fp = fn = 0
    for s in common:
        pred_true = {mapping[g] for g in pred_sets.get(s, set())} - {"(none)"}
        truth = true_sets[s]
        tp += len(pred_true & truth)
        fp += len(pred_true - truth)
        fn += len(truth - pred_true)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0

    # 4) False merges (a predicted gap mixing different true gaps) / false splits (one true gap in several)
    false_merges = [g for g, c in votes.items() if len([k for k in c if k != "(none)"]) > 1]
    true_to_pred = defaultdict(set)
    for g, tg in mapping.items():
        true_to_pred[tg].add(g)
    false_splits = {tg: sorted(gs) for tg, gs in true_to_pred.items() if len(gs) > 1 and tg != "(none)"}

    n_true_gaps = len({g for s in true_sets.values() for g in s})
    return {
        "items_evaluated": len(common),
        "classification_accuracy": correct / len(common) if common else 0.0,
        "confusion": confusion,
        "gap_precision": precision,
        "gap_recall": recall,
        "true_gaps": n_true_gaps,
        "predicted_gaps": len(votes),
        "false_merges": false_merges,
        "false_splits": false_splits,
        "mapping": mapping,
        "misclassified": [
            {"source_id": s, "expected": lab.loc[s, "expected_class"],
             "predicted": rec[s].get("classification"), "rationale": rec[s].get("rationale", "")}
            for s in common if rec[s].get("classification") != lab.loc[s, "expected_class"]],
    }

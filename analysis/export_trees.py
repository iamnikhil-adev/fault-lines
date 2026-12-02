"""Serving export (PLAN 8.3, step 4.6): XGBoost AFT trees as plain JSON, plus a reference evaluator.

Called by scripts/make_tree_fixture.py and tests/test_export_trees.py; the Worker evaluator in
worker/src/trees.ts must match `margin` here within 1e-6.

Format: {"columns", "base_margin", "sigma", "trees"}. A tree is a list of nodes indexed densely;
a split is [feature, threshold, yes, no, missing] (go to `yes` when value < threshold), a leaf is
[-1, value]. Margin = base_margin + sum of leaves; minutes at quantile q = exp(margin + sigma*z_q).
"""

import json
import math
from typing import Any

import xgboost as xgb

from analysis.models import COLUMNS, SIGMA


def _flatten(root: dict[str, Any]) -> list[list[float]]:
    nodes: dict[int, dict[str, Any]] = {}
    stack = [root]
    while stack:
        node = stack.pop()
        nodes[node["nodeid"]] = node
        stack.extend(node.get("children", []))
    index = {nodeid: i for i, nodeid in enumerate(sorted(nodes))}
    out: list[list[float]] = []
    for nodeid in sorted(nodes):
        n = nodes[nodeid]
        if "leaf" in n:
            out.append([-1, n["leaf"]])
        else:
            out.append(
                [
                    COLUMNS.index(n["split"]),
                    n["split_condition"],
                    index[n["yes"]],
                    index[n["no"]],
                    index[n["missing"]],
                ]
            )
    return out


def export(booster: xgb.Booster) -> dict[str, Any]:
    params = json.loads(booster.save_config())["learner"]["learner_model_param"]
    base_score = float(params["base_score"].strip("[]"))
    return {
        "columns": COLUMNS,
        "base_margin": math.log(base_score),  # AFT's link is log
        "sigma": SIGMA,
        "trees": [_flatten(json.loads(t)) for t in booster.get_dump(dump_format="json")],
    }


def margin(model: dict[str, Any], row: list[float | None]) -> float:
    """Reference evaluator; None is a missing value."""
    total = model["base_margin"]
    for tree in model["trees"]:
        node = tree[0]
        while node[0] >= 0:
            feature, threshold, yes, no, missing = node
            value = row[int(feature)]
            node = tree[int(missing if value is None else yes if value < threshold else no)]
        total += node[1]
    return float(total)

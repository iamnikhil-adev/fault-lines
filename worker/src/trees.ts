// Evaluator for the exported XGBoost AFT trees (PLAN 8.3, step 4.6). No runtime library.
// Format and reference implementation: analysis/export_trees.py; parity is tested to 1e-6.

export type Node = number[]; // split: [feature, threshold, yes, no, missing]; leaf: [-1, value]
export interface TreeModel {
  columns: string[];
  base_margin: number;
  sigma: number;
  trees: Node[][];
}

const CAP_MINUTES = 14 * 24 * 60;
const Z_10_50_90 = [-1.2815515655446004, 0, 1.2815515655446004];

/** `null` marks a missing value. */
export function margin(model: TreeModel, row: (number | null)[]): number {
  let total = model.base_margin;
  for (const tree of model.trees) {
    let node = tree[0]!;
    while (node[0]! >= 0) {
      const value = row[node[0]!];
      const next = value === null || value === undefined ? node[4]! : value < node[1]! ? node[2]! : node[3]!;
      node = tree[next]!;
    }
    total += node[1]!;
  }
  return total;
}

/** Minutes at the 10th, 50th and 90th percentile, capped at 14 days. */
export function quantiles(model: TreeModel, row: (number | null)[]): number[] {
  const m = margin(model, row);
  return Z_10_50_90.map((z) => Math.min(Math.exp(m + model.sigma * z), CAP_MINUTES));
}

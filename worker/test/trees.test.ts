// Parity with the Python reference evaluator (analysis/export_trees.py) on a generated fixture.
import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { margin, quantiles, type TreeModel } from "../src/trees";

const fixture = JSON.parse(
  readFileSync(new URL("./fixtures/aft_trees.json", import.meta.url), "utf-8"),
) as { model: TreeModel; cases: { row: (number | null)[]; margin: number }[] };

describe("tree evaluator parity", () => {
  test("fixture exercises missing values and many trees", () => {
    expect(fixture.model.trees.length).toBeGreaterThan(10);
    expect(fixture.cases.some((c) => c.row.includes(null))).toBe(true);
  });

  test("margins match Python within 1e-6", () => {
    for (const c of fixture.cases) {
      expect(Math.abs(margin(fixture.model, c.row) - c.margin)).toBeLessThan(1e-6);
    }
  });

  test("quantiles are ordered and capped at 14 days", () => {
    for (const c of fixture.cases) {
      const [lo, mid, hi] = quantiles(fixture.model, c.row);
      expect(lo!).toBeLessThan(mid!);
      expect(mid!).toBeLessThan(hi!);
      expect(hi!).toBeLessThanOrEqual(14 * 24 * 60);
    }
  });
});

// Parity with the Python normaliser: same fixtures, byte-identical canonical output.
import { readdirSync, readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { ADAPTERS, byCodePoint, canonicalJson, parseTime } from "../src/normalise";

const fixtures = new URL("../../collector/fixtures/", import.meta.url);
const read = (path: string): string => readFileSync(new URL(path, fixtures), "utf-8");
const cases = readdirSync(fixtures).filter((name) => name.endsWith(".json"));

describe("golden parity", () => {
  test("every adapter has a fixture", () => {
    const covered = new Set(cases.map((name) => JSON.parse(read(name)).adapter));
    expect(covered).toEqual(new Set(Object.keys(ADAPTERS)));
  });

  test.each(cases)("%s", async (name) => {
    const input = JSON.parse(read(name));
    const result = await ADAPTERS[input.adapter]!(input.service, input.payloads);
    const output = { incidents: result.incidents, quarantined: result.quarantine.length };
    expect(`${canonicalJson(output)}\n`).toBe(read(`golden/${name}`));
  });
});

test("strings sort by code point, like Python", () => {
  expect(["\u{1d538}", "Ａ", "a"].sort(byCodePoint)).toEqual(["a", "Ａ", "\u{1d538}"]);
});

test("only real, zoned timestamps are accepted", () => {
  expect(parseTime("2025-03-04T10:15:00.1239+05:30")).toBe(Date.UTC(2025, 2, 4, 4, 45, 0, 123));
  for (const bad of ["2025-01-01T00:00:00", "2025-02-30T00:00:00Z", "yesterday", "2025-01-01Z"]) {
    expect(parseTime(bad)).toBeNull();
  }
});

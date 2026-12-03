import { describe, expect, it } from "vitest";

import en from "../i18n/en.json";
import si from "../i18n/si.json";

const FORBIDDEN = ["eligible", "approved", "safe", "fraud", "fake"];

function flatten(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (value && typeof value === "object") {
    return Object.values(value).flatMap(flatten);
  }
  return [];
}

describe.each([
  ["en", en as Record<string, unknown>],
  ["si", si as Record<string, unknown>],
])("%s strings", (_name, dictionary) => {
  it("never says eligible, approved or safe", () => {
    const offending = flatten(dictionary).filter((text) =>
      FORBIDDEN.some((word) => text.toLowerCase().includes(word)),
    );
    expect(offending).toEqual([]);
  });
});

describe("si.json", () => {
  it("is flagged for native speaker review", () => {
    expect(si._review_status).toBe("needs native speaker review");
  });

  it("translates every English key except the metadata marker", () => {
    const missing = Object.keys(en).filter((key) => !(key in si));
    expect(missing).toEqual([]);
  });
});

import { describe, expect, it } from "vitest";

import en from "../i18n/en.json";
import si from "../i18n/si.json";
import ta from "../i18n/ta.json";

const FORBIDDEN = ["eligible", "approved", "safe", "fraud", "fake"];

function flatten(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (value && typeof value === "object") {
    return Object.values(value).flatMap(flatten);
  }
  return [];
}

function keys(dictionary: Record<string, unknown>): string[] {
  return Object.keys(dictionary)
    .filter((key) => !key.startsWith("_"))
    .sort();
}

describe.each([
  ["en", en as Record<string, unknown>],
  ["si", si as Record<string, unknown>],
  ["ta", ta as Record<string, unknown>],
])("%s strings", (_name, dictionary) => {
  it("never says eligible, approved or safe", () => {
    const offending = flatten(dictionary).filter((text) =>
      FORBIDDEN.some((word) => new RegExp(`\\b${word}\\b`, "i").test(text)),
    );
    expect(offending).toEqual([]);
  });
});

describe.each([
  ["si", si as Record<string, unknown>],
  ["ta", ta as Record<string, unknown>],
])("%s.json", (_name, dictionary) => {
  it("is flagged for native speaker review", () => {
    expect(dictionary._review_status).toBe("needs native speaker review");
  });

  it("has exactly the English keys (nothing missing, nothing extra)", () => {
    expect(keys(dictionary)).toEqual(keys(en as Record<string, unknown>));
  });

  it("translates every entry", () => {
    const empty = keys(dictionary).filter(
      (key) => !String(dictionary[key] ?? "").trim(),
    );
    expect(empty).toEqual([]);
  });
});

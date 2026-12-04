import { describe, expect, it } from "vitest";

import { ApiError } from "../api";
import { errorMessage } from "../errors";
import { translate } from "../i18n";

const t = (key: string, vars?: Record<string, string | number>) => translate("en", key, vars);

describe("errorMessage (SPEC-011)", () => {
  it("maps a network failure", () => {
    expect(errorMessage(new ApiError(0, new TypeError("x"), "x"), t)).toBe(t("errors.network"));
  });
  it("maps a timeout", () => {
    expect(errorMessage(new ApiError(0, "timeout", "x"), t)).toBe(t("capture.timeout"));
  });
  it("maps 413 too large", () => {
    expect(errorMessage(new ApiError(413, { code: "too_large" }, "x"), t)).toBe(t("errors.too_large"));
  });
  it("maps 503 when every model is busy", () => {
    const err = new ApiError(503, { code: "models_busy", attempts: [] }, "x");
    expect(errorMessage(err, t)).toBe(t("errors.models_busy"));
  });
  it("maps 503 without a code to unavailable", () => {
    expect(errorMessage(new ApiError(503, "GEMINI_API_KEY is not set", "x"), t)).toBe(
      t("errors.unavailable"),
    );
  });
  it("shows a short code for unknown server errors, never a stack trace", () => {
    const message = errorMessage(new ApiError(500, "Traceback (most recent call last)...", "x"), t);
    expect(message).toBe(t("errors.unknown", { code: 500 }));
    expect(message).not.toContain("Traceback");
  });
  it("falls back for non-API errors", () => {
    expect(errorMessage(new Error("boom"), t)).toBe(t("common.error"));
  });
});

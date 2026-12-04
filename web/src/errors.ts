import { ApiError } from "./api";

type Translate = (key: string, vars?: Record<string, string | number>) => string;

function detailCode(detail: unknown): string | undefined {
  if (detail && typeof detail === "object" && "code" in detail) {
    return String((detail as { code: unknown }).code);
  }
  return undefined;
}

/** SPEC-011: one plain, translated message per failure; never a stack trace. */
export function errorMessage(caught: unknown, t: Translate): string {
  if (!(caught instanceof ApiError)) return t("common.error");
  if (caught.status === 0) {
    return caught.detail === "timeout" ? t("capture.timeout") : t("errors.network");
  }
  if (caught.status === 413) return t("errors.too_large");
  if (caught.status === 503) {
    const code = detailCode(caught.detail);
    if (code === "models_busy") return t("errors.models_busy");
    if (code === "model_error") return t("errors.model_error");
    return t("errors.unavailable");
  }
  if (caught.status >= 400 && caught.status < 500 && caught.message) return caught.message;
  return t("errors.unknown", { code: caught.status });
}

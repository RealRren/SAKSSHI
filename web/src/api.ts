import type {
  AssessmentPayload,
  Detail,
  Health,
  Inspection,
  IntegrityFlag,
  ObservationPayload,
  Note,
  ObservationRow,
  ReportVersion,
  Ruleset,
} from "./types";

const REVIEWER_KEY = "saakshi.reviewer";
const API_PREFIX = "/api";
export const EXTRACT_TIMEOUT_MS = 120_000;

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, detail: unknown, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function getStoredReviewer(): string {
  return localStorage.getItem(REVIEWER_KEY) ?? "";
}

export function storeReviewer(name: string): void {
  localStorage.setItem(REVIEWER_KEY, name.trim());
}

export function clearReviewer(): void {
  localStorage.removeItem(REVIEWER_KEY);
}

function messageFromDetail(status: number, detail: unknown): string {
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) =>
        item && typeof item === "object" && "msg" in item ? String((item as { msg: unknown }).msg) : "",
      )
      .filter(Boolean);
    if (messages.length) return messages.join("; ");
  }
  if (detail && typeof detail === "object" && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  return `Request failed (${status})`;
}

function parseJson(text: string): unknown {
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

function errorFromBody(status: number, parsed: unknown): ApiError {
  const detail =
    parsed && typeof parsed === "object" && "detail" in parsed
      ? (parsed as { detail: unknown }).detail
      : parsed;
  return new ApiError(status, detail, messageFromDetail(status, detail));
}

type RequestOptions = RequestInit & { timeoutMs?: number };

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { timeoutMs, ...init } = options;
  const headers = new Headers(init.headers);
  const reviewer = getStoredReviewer();
  if (reviewer) headers.set("X-Reviewer", reviewer);
  const body = init.body;
  if (typeof body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const controller = new AbortController();
  const timer = timeoutMs ? setTimeout(() => controller.abort(), timeoutMs) : null;
  let response: Response;
  try {
    response = await fetch(`${API_PREFIX}${path}`, { ...init, headers, signal: controller.signal });
  } catch (error) {
    if (controller.signal.aborted) {
      throw new ApiError(0, "timeout", "The request timed out.");
    }
    throw new ApiError(0, error, "The server could not be reached.");
  } finally {
    if (timer !== null) clearTimeout(timer);
  }

  const text = await response.text();
  const parsed = parseJson(text);
  if (!response.ok) {
    throw errorFromBody(response.status, parsed);
  }
  return parsed as T;
}

function json(body: unknown): RequestInit {
  return { method: "POST", body: JSON.stringify(body) };
}

export const api = {
  health: () => request<Health>("/health"),
  ruleset: () => request<Ruleset>("/ruleset"),

  listInspections: (status?: string) =>
    request<Inspection[]>(`/inspections${status ? `?status=${encodeURIComponent(status)}` : ""}`),

  getInspection: (id: string) => request<Detail>(`/inspections/${encodeURIComponent(id)}`),

  createInspection: (body: {
    household_ref: string;
    gn_division: string;
    building_type: string;
    language: string;
  }) => request<Inspection>("/inspections", json(body)),

  uploadClip: (
    id: string,
    component: string,
    file: File,
    onProgress?: (percent: number | null) => void,
  ): Promise<{ clip_id: number; frames: string[]; media_kind: string }> => {
    const form = new FormData();
    form.append("component", component);
    form.append("file", file);

    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_PREFIX}/inspections/${encodeURIComponent(id)}/clips`);
      const reviewer = getStoredReviewer();
      if (reviewer) xhr.setRequestHeader("X-Reviewer", reviewer);

      if (onProgress && xhr.upload) {
        xhr.upload.onprogress = (event) => {
          if (event.lengthComputable && event.total > 0) {
            const percent = Math.min(
              100,
              Math.max(0, Math.round((event.loaded / event.total) * 100)),
            );
            onProgress(percent);
          } else {
            onProgress(null);
          }
        };
      }

      xhr.onload = () => {
        const parsed = parseJson(xhr.responseText);
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsed as { clip_id: number; frames: string[]; media_kind: string });
        } else {
          reject(errorFromBody(xhr.status, parsed));
        }
      };

      xhr.onerror = () => {
        reject(new ApiError(0, null, "The server could not be reached."));
      };

      xhr.onabort = () => {
        reject(new ApiError(0, "abort", "The upload was cancelled."));
      };

      xhr.ontimeout = () => {
        reject(new ApiError(0, "timeout", "The request timed out."));
      };

      xhr.send(form);
    });
  },

  extractComponent: (id: string, component: string) =>
    request<{
      stored: { id: number; review_status: string }[];
      rejected: { reason: string; observation: ObservationPayload }[];
      not_observable: string[];
      superseded_observation_ids: number[];
      retries?: number;
    }>(`/inspections/${encodeURIComponent(id)}/components/${encodeURIComponent(component)}/extract`, {
      ...json({}),
      timeoutMs: EXTRACT_TIMEOUT_MS,
    }),

  reviewObservation: (
    observationId: number,
    body: { action: "accept" | "edit" | "reject"; edits?: Record<string, unknown>; reason?: string },
  ) =>
    request<ObservationRow>(`/observations/${observationId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  addObservation: (id: string, body: ObservationPayload) =>
    request<ObservationRow>(`/inspections/${encodeURIComponent(id)}/observations`, json(body)),

  saveAssessmentInput: (id: string, payload: AssessmentPayload) =>
    request<{ payload: AssessmentPayload }>(
      `/inspections/${encodeURIComponent(id)}/assessment-input`,
      { method: "PUT", body: JSON.stringify(payload) },
    ),

  assess: (id: string) =>
    request<{ assessment_id: number; result: unknown }>(
      `/inspections/${encodeURIComponent(id)}/assess`,
      json({}),
    ),

  listReports: (id: string) =>
    request<ReportVersion[]>(`/inspections/${encodeURIComponent(id)}/reports`),

  createReport: (id: string, lang: "si" | "ta" | "en") =>
    request<ReportVersion>(`/inspections/${encodeURIComponent(id)}/reports`, json({ lang })),

  addTypedNote: (id: string, component: string, text: string, lang: string) => {
    const form = new FormData();
    form.append("kind", "typed");
    form.append("text", text);
    form.append("lang", lang);
    return request<{ note: Note; processed: boolean }>(
      `/inspections/${encodeURIComponent(id)}/components/${encodeURIComponent(component)}/notes`,
      { method: "POST", body: form },
    );
  },

  addVoiceNote: (id: string, component: string, audio: Blob, lang: string) => {
    const form = new FormData();
    form.append("kind", "voice");
    form.append("lang", lang);
    form.append("file", audio, `note.${audio.type.includes("ogg") ? "ogg" : "webm"}`);
    return request<{ note: Note; processed: boolean }>(
      `/inspections/${encodeURIComponent(id)}/components/${encodeURIComponent(component)}/notes`,
      { method: "POST", body: form },
    );
  },

  fetchNoteAudio: async (noteId: number): Promise<Blob> => {
    const headers = new Headers();
    const reviewer = getStoredReviewer();
    if (reviewer) headers.set("X-Reviewer", reviewer);
    const response = await fetch(`${API_PREFIX}/notes/${noteId}/audio`, { headers });
    if (!response.ok) {
      throw new ApiError(response.status, null, `Note ${noteId} audio could not be loaded.`);
    }
    return response.blob();
  },

  reportUrl: (reportId: number) => `${API_PREFIX}/reports/${reportId}`,

  listIntegrity: (id: string) =>
    request<{ inspection_id: string; flags: IntegrityFlag[] }>(
      `/inspections/${encodeURIComponent(id)}/integrity`,
    ),

  rerunIntegrity: (id: string) =>
    request<{ inspection_id: string; flags: IntegrityFlag[] }>(
      `/inspections/${encodeURIComponent(id)}/integrity`,
      json({}),
    ),

  acknowledgeIntegrityFlag: (flagId: number, reason: string) =>
    request<IntegrityFlag>(`/integrity-flags/${flagId}`, {
      method: "PATCH",
      body: JSON.stringify({ reason }),
    }),
};

/**
 * Frame images need the reviewer header too, so they cannot be plain <img> URLs.
 * `thumb` asks for the downscaled copy, which does not count as a view (D9).
 */
export function frameUrl(frameId: string, thumb = false): string {
  const suffix = thumb ? "?thumb=1" : "";
  return `${API_PREFIX}/frames/${encodeURIComponent(frameId)}${suffix}`;
}

export async function fetchFrameBlob(
  frameId: string,
  options: { thumb?: boolean } = {},
): Promise<Blob> {
  const headers = new Headers();
  const reviewer = getStoredReviewer();
  if (reviewer) headers.set("X-Reviewer", reviewer);
  const response = await fetch(frameUrl(frameId, options.thumb ?? true), { headers });
  if (!response.ok) {
    throw new ApiError(response.status, null, `Frame ${frameId} could not be loaded.`);
  }
  return response.blob();
}

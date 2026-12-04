import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, clearReviewer, storeReviewer } from "../api";

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(body),
  } as unknown as Response;
}

class FakeXMLHttpRequest {
  static instances: FakeXMLHttpRequest[] = [];
  method = "";
  url = "";
  headers: Record<string, string> = {};
  body: unknown = null;
  status = 200;
  responseText = "";
  upload: { onprogress: ((event: ProgressEvent) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  ontimeout: (() => void) | null = null;

  constructor() {
    FakeXMLHttpRequest.instances.push(this);
  }

  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }

  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }

  send(body: unknown) {
    this.body = body;
  }
}

describe("api client", () => {
  beforeEach(() => {
    clearReviewer();
    FakeXMLHttpRequest.instances = [];
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("attaches the reviewer header to every request", async () => {
    const fetchMock = vi.fn(async () => jsonResponse([]));
    vi.stubGlobal("fetch", fetchMock);
    storeReviewer("officer-a");

    await api.listInspections();
    await api.health();
    await api.getInspection("insp-001");
    await api.createInspection({
      household_ref: "HH-001",
      gn_division: "GN-42",
      building_type: "load_bearing_wall_building",
      language: "si",
    });

    expect(fetchMock).toHaveBeenCalledTimes(4);
    for (const call of fetchMock.mock.calls) {
      const [, init] = call as unknown as [string, RequestInit];
      const headers = init.headers as Headers;
      expect(headers.get("X-Reviewer")).toBe("officer-a");
    }
    const [, writeInit] = fetchMock.mock.calls[3] as unknown as [string, RequestInit];
    expect((writeInit.headers as Headers).get("Content-Type")).toBe("application/json");
  });

  it("sends no reviewer header before a name is stored", async () => {
    const fetchMock = vi.fn(async () => jsonResponse([]));
    vi.stubGlobal("fetch", fetchMock);

    await api.listInspections();

    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect((init.headers as Headers).has("X-Reviewer")).toBe(false);
  });

  it("surfaces the FastAPI validation message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          {
            detail: [
              {
                loc: ["body", "household_ref"],
                msg: "Value error, household_ref looks like a Sri Lankan NIC",
                type: "value_error",
              },
            ],
          },
          422,
        ),
      ),
    );

    await expect(
      api.createInspection({
        household_ref: "901234567V",
        gn_division: "GN-42",
        building_type: "load_bearing_wall_building",
        language: "si",
      }),
    ).rejects.toThrow(ApiError);

    await expect(
      api.createInspection({
        household_ref: "901234567V",
        gn_division: "GN-42",
        building_type: "load_bearing_wall_building",
        language: "si",
      }),
    ).rejects.toThrow(/NIC/);
  });

  it("uploads clips via XMLHttpRequest and reports upload progress", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXMLHttpRequest);
    storeReviewer("officer-a");

    const file = new File(["video"], "walls.mp4", { type: "video/mp4" });
    const progressEvents: Array<number | null> = [];
    const promise = api.uploadClip("insp-001", "walls", file, (percent) => {
      progressEvents.push(percent);
    });

    const xhr = FakeXMLHttpRequest.instances[0];
    expect(xhr.method).toBe("POST");
    expect(xhr.url).toBe("/api/inspections/insp-001/clips");
    expect(xhr.headers["X-Reviewer"]).toBe("officer-a");
    expect(xhr.body).toBeInstanceOf(FormData);
    expect((xhr.body as FormData).get("component")).toBe("walls");
    expect((xhr.body as FormData).get("file")).toBe(file);

    xhr.upload.onprogress?.({ lengthComputable: false, loaded: 0, total: 0 } as ProgressEvent);
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 25, total: 100 } as ProgressEvent);
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 100, total: 100 } as ProgressEvent);

    xhr.status = 200;
    xhr.responseText = JSON.stringify({
      clip_id: 4,
      frames: ["insp-001-walls-0000"],
      media_kind: "video",
    });
    xhr.onload?.();

    const result = await promise;
    expect(progressEvents).toEqual([null, 25, 100]);
    expect(result.clip_id).toBe(4);
  });

  it("rejects uploadClip with ApiError on HTTP or network errors", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXMLHttpRequest);
    const file = new File(["img"], "roof.jpg", { type: "image/jpeg" });

    const httpPromise = api.uploadClip("insp-001", "roof", file);
    const xhr1 = FakeXMLHttpRequest.instances[0];
    xhr1.status = 422;
    xhr1.responseText = JSON.stringify({ detail: "Unsupported media type" });
    xhr1.onload?.();
    await expect(httpPromise).rejects.toThrow(/Unsupported media type/);

    const netPromise = api.uploadClip("insp-001", "roof", file);
    const xhr2 = FakeXMLHttpRequest.instances[1];
    xhr2.onerror?.();
    await expect(netPromise).rejects.toThrow(ApiError);
  });
});

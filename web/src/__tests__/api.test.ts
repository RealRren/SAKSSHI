import { beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, clearReviewer, storeReviewer } from "../api";

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(body),
  } as unknown as Response;
}

describe("api client", () => {
  beforeEach(() => {
    clearReviewer();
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
});

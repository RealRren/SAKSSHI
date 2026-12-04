import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, fetchFrameBlob } from "../api";
import { CaptureScreen } from "../screens/CaptureScreen";
import { detail, ruleset } from "../test/fixtures";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    fetchFrameBlob: vi.fn(),
    api: {
      ...actual.api,
      getInspection: vi.fn(),
      listIntegrity: vi.fn(),
    },
  };
});

class FakeXMLHttpRequest {
  static instances: FakeXMLHttpRequest[] = [];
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

  open() {}
  setRequestHeader() {}
  send() {}
}

describe("capture screen upload progress", () => {
  beforeEach(() => {
    FakeXMLHttpRequest.instances = [];
    vi.stubGlobal("XMLHttpRequest", FakeXMLHttpRequest);
    vi.mocked(api.getInspection).mockResolvedValue(detail);
    vi.mocked(api.listIntegrity).mockResolvedValue({ inspection_id: "insp-001", flags: [] });
    vi.mocked(fetchFrameBlob).mockResolvedValue(new Blob(["img"], { type: "image/jpeg" }));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows an upload progress bar driven by XMLHttpRequest progress events", async () => {
    const user = userEvent.setup();
    render(
      <CaptureScreen
        inspectionId="insp-001"
        lang="en"
        ruleset={ruleset}
        onReview={() => {}}
      />,
    );

    const roofCard = await screen.findByTestId("component-roof");
    const fileInput = within(roofCard).getByLabelText("Roof: Add photo or clip");
    const file = new File(["video"], "roof.mp4", { type: "video/mp4" });

    await user.upload(fileInput, file);

    expect(FakeXMLHttpRequest.instances).toHaveLength(1);
    const bar = within(roofCard).getByRole("progressbar");
    expect(bar).not.toHaveAttribute("value");
    expect(within(roofCard).getByText("Uploading…")).toBeInTheDocument();

    const xhr = FakeXMLHttpRequest.instances[0];
    act(() => {
      xhr.upload.onprogress?.({ lengthComputable: true, loaded: 45, total: 100 } as ProgressEvent);
    });
    expect(bar).toHaveAttribute("max", "100");
    expect(bar).toHaveAttribute("value", "45");
    expect(within(roofCard).getByText("Uploading… 45%")).toBeInTheDocument();

    act(() => {
      xhr.status = 200;
      xhr.responseText = JSON.stringify({
        clip_id: 2,
        frames: ["insp-001-roof-0000"],
        media_kind: "video",
      });
      xhr.onload?.();
    });

    await waitFor(() =>
      expect(within(roofCard).queryByRole("progressbar")).not.toBeInTheDocument(),
    );
  });

  it("hides the progress bar and displays an error when the upload fails", async () => {
    const user = userEvent.setup();
    render(
      <CaptureScreen
        inspectionId="insp-001"
        lang="en"
        ruleset={ruleset}
        onReview={() => {}}
      />,
    );

    const roofCard = await screen.findByTestId("component-roof");
    const fileInput = within(roofCard).getByLabelText("Roof: Add photo or clip");
    await user.upload(fileInput, new File(["img"], "roof.jpg", { type: "image/jpeg" }));

    const xhr = FakeXMLHttpRequest.instances[0];
    act(() => {
      xhr.status = 400;
      xhr.responseText = JSON.stringify({ detail: "Unsupported file" });
      xhr.onload?.();
    });

    await waitFor(() =>
      expect(within(roofCard).queryByRole("progressbar")).not.toBeInTheDocument(),
    );
    expect(within(roofCard).getByText("Unsupported file")).toBeInTheDocument();
  });
});

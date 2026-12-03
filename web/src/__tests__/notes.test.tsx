import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { VoiceNoteRecorder } from "../components/VoiceNoteRecorder";

class FakeMediaRecorder {
  static instances: FakeMediaRecorder[] = [];
  state: "inactive" | "recording" = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;

  constructor(public stream: MediaStream) {
    FakeMediaRecorder.instances.push(this);
  }

  start() {
    this.state = "recording";
  }

  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["voice"], { type: "audio/webm" }) });
    this.onstop?.();
  }
}

function mockMicrophone(granted: boolean) {
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: {
      getUserMedia: granted
        ? vi.fn().mockResolvedValue({ getTracks: () => [{ stop: vi.fn() }] })
        : vi.fn().mockRejectedValue(new Error("Permission denied")),
    },
  });
}

beforeEach(() => {
  FakeMediaRecorder.instances = [];
  vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
  mockMicrophone(true);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("voice note recorder", () => {
  it("records, stops and hands the audio to the parent", async () => {
    const user = userEvent.setup();
    const onRecorded = vi.fn().mockResolvedValue(undefined);
    render(<VoiceNoteRecorder lang="en" onRecorded={onRecorded} />);

    await user.click(screen.getByRole("button", { name: "Record voice note" }));
    expect(
      await screen.findByRole("button", { name: "Stop and upload" }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Stop and upload" }));
    await waitFor(() => expect(onRecorded).toHaveBeenCalledTimes(1));
    expect(onRecorded.mock.calls[0][0]).toBeInstanceOf(Blob);
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Record voice note" }),
      ).toBeEnabled(),
    );
  });

  it("shows a typed-note hint when the microphone is unavailable", async () => {
    mockMicrophone(false);
    const user = userEvent.setup();
    render(<VoiceNoteRecorder lang="en" onRecorded={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "Record voice note" }));
    expect(
      await screen.findByText("Microphone unavailable. Type the note instead."),
    ).toBeInTheDocument();
  });

  it("shows an upload error and returns to idle", async () => {
    const user = userEvent.setup();
    const onRecorded = vi.fn().mockRejectedValue(new Error("upload failed"));
    render(<VoiceNoteRecorder lang="en" onRecorded={onRecorded} />);

    await user.click(screen.getByRole("button", { name: "Record voice note" }));
    await user.click(await screen.findByRole("button", { name: "Stop and upload" }));

    expect(await screen.findByText("upload failed")).toBeInTheDocument();
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Record voice note" }),
      ).toBeEnabled(),
    );
  });
});

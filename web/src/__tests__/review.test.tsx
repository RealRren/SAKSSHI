import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api";
import { ReviewScreen } from "../screens/ReviewScreen";
import { detail, ruleset } from "../test/fixtures";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    api: {
      ...actual.api,
      getInspection: vi.fn(),
      reviewObservation: vi.fn(),
      addObservation: vi.fn(),
    },
    fetchFrameBlob: vi.fn(async () => new Blob(["frame"], { type: "image/jpeg" })),
  };
});

describe("review screen", () => {
  it("keeps Accept disabled until every cited frame has been opened", async () => {
    const user = userEvent.setup();
    vi.mocked(api.getInspection).mockResolvedValue(detail);

    render(
      <ReviewScreen inspectionId="insp-001" lang="en" ruleset={ruleset} onAssessment={() => {}} />,
    );

    await screen.findByTestId("observation-7");
    const accept = screen.getByRole("button", { name: "Accept" });
    expect(accept).toBeDisabled();

    // Opening the card loads both cited frames; Accept only enables after they show.
    await user.click(screen.getByRole("button", { name: /Crack above the door/ }));
    await waitFor(() => expect(screen.getByTestId("frames-7")).toBeInTheDocument());
    await waitFor(() => expect(accept).toBeEnabled());

    await user.click(accept);
    await waitFor(() =>
      expect(vi.mocked(api.reviewObservation)).toHaveBeenCalledWith(7, { action: "accept" }),
    );
  });

  it("requires a reason before rejecting", async () => {
    const user = userEvent.setup();
    vi.mocked(api.getInspection).mockResolvedValue(detail);

    render(
      <ReviewScreen inspectionId="insp-001" lang="en" ruleset={ruleset} onAssessment={() => {}} />,
    );
    await screen.findByTestId("observation-7");

    await user.click(screen.getByRole("button", { name: "Reject" }));
    const confirm = screen.getByRole("button", { name: "Reject observation" });
    expect(confirm).toBeDisabled();

    await user.type(screen.getByLabelText("Reason (required)"), "Corner not visible.");
    expect(confirm).toBeEnabled();
    await user.click(confirm);
    await waitFor(() =>
      expect(vi.mocked(api.reviewObservation)).toHaveBeenCalledWith(7, {
        action: "reject",
        reason: "Corner not visible.",
      }),
    );
  });
});

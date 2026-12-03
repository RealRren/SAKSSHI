import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api";
import { AssessmentScreen } from "../screens/AssessmentScreen";
import { detail, ruleset } from "../test/fixtures";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    api: {
      ...actual.api,
      getInspection: vi.fn(),
      saveAssessmentInput: vi.fn(),
      assess: vi.fn(),
    },
  };
});

describe("assessment screen", () => {
  it("sends null for every unknown nbro boolean and every unmeasured field", async () => {
    const user = userEvent.setup();
    const onResult = vi.fn();
    vi.mocked(api.getInspection).mockResolvedValue(detail);
    vi.mocked(api.saveAssessmentInput).mockResolvedValue({ payload: {} as never });
    vi.mocked(api.assess).mockResolvedValue({ assessment_id: 1, result: {} });

    render(
      <AssessmentScreen
        inspectionId="insp-001"
        lang="en"
        ruleset={ruleset}
        onResult={onResult}
      />,
    );

    await screen.findByRole("heading", { name: "Assessment input" });
    await waitFor(() =>
      expect(screen.getByLabelText("NBRO landslide recommendation")).toBeInTheDocument(),
    );

    await user.click(screen.getByRole("button", { name: "Run assessment" }));

    await waitFor(() => expect(api.saveAssessmentInput).toHaveBeenCalled());
    const payload = vi.mocked(api.saveAssessmentInput).mock.calls[0][1];
    expect(payload.building_type).toBe("load_bearing_wall_building");
    expect(payload.nbro_landslide_recommendation).toBeNull();
    expect(payload.nbro_unsuitable_certificate).toBeNull();
    expect(payload.wall_tilt_mm).toBeNull();
    expect(payload.wall_material).toBeNull();
    expect(payload.component_damage_percent).toEqual({});
    expect(api.assess).toHaveBeenCalledWith("insp-001");
    expect(onResult).toHaveBeenCalled();
  });

  it("sends yes/no as booleans and numbers only when typed", async () => {
    const user = userEvent.setup();
    vi.mocked(api.getInspection).mockResolvedValue(detail);
    vi.mocked(api.saveAssessmentInput).mockResolvedValue({ payload: {} as never });

    render(
      <AssessmentScreen
        inspectionId="insp-001"
        lang="en"
        ruleset={ruleset}
        onResult={() => {}}
      />,
    );

    await screen.findByRole("heading", { name: "Assessment input" });
    await user.selectOptions(screen.getByLabelText("NBRO landslide recommendation"), "yes");
    await user.click(screen.getByLabelText("Not measured"));
    await user.type(screen.getByLabelText("Wall tilt"), "30");
    await user.click(screen.getByRole("button", { name: "Save input" }));

    await waitFor(() => expect(api.saveAssessmentInput).toHaveBeenCalled());
    const payload = vi.mocked(api.saveAssessmentInput).mock.calls[0][1];
    expect(payload.nbro_landslide_recommendation).toBe(true);
    expect(payload.wall_tilt_mm).toBe(30);
  });
});

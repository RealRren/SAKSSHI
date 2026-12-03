import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api";
import { ResultScreen } from "../screens/ResultScreen";
import { assessedDetail, detail } from "../test/fixtures";
import type { ReportVersion } from "../types";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    api: {
      ...actual.api,
      getInspection: vi.fn(),
      listReports: vi.fn(),
      createReport: vi.fn(),
    },
  };
});

const versionOne: ReportVersion = {
  id: 5,
  inspection_id: "insp-001",
  report_ref: "insp-001-R01",
  version: 1,
  lang: "en",
  assessment_id: 3,
  html_sha256: "c".repeat(64),
  created_by: "officer-a",
  created_at: "2026-12-03T10:30:00+00:00",
};

const versionTwo: ReportVersion = { ...versionOne, id: 6, version: 2, lang: "si" };

describe("result screen evidence report", () => {
  beforeEach(() => {
    vi.mocked(api.listReports).mockResolvedValue([]);
  });

  it("hides the report section until an assessment exists", async () => {
    vi.mocked(api.getInspection).mockResolvedValue(detail);

    render(<ResultScreen inspectionId="insp-001" lang="en" />);

    await screen.findByText(/No assessment yet/);
    expect(screen.queryByTestId("report-section")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Generate report" })).not.toBeInTheDocument();
  });

  it("lists versions and generates a report in the inspection language", async () => {
    const user = userEvent.setup();
    vi.mocked(api.getInspection).mockResolvedValue(assessedDetail);
    vi.mocked(api.listReports)
      .mockResolvedValueOnce([versionOne])
      .mockResolvedValueOnce([versionTwo, versionOne]);
    vi.mocked(api.createReport).mockResolvedValue(versionTwo);

    render(<ResultScreen inspectionId="insp-001" lang="en" />);

    await screen.findByTestId("report-section");
    await screen.findByText(/Version 1/);
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute(
      "href",
      "/api/reports/5",
    );

    await user.click(screen.getByRole("button", { name: "Generate report" }));

    await waitFor(() =>
      expect(vi.mocked(api.createReport)).toHaveBeenCalledWith("insp-001", "si"),
    );
    await waitFor(() => expect(screen.getAllByRole("link", { name: "Open" })).toHaveLength(2));
    expect(screen.getByText(/Version 2/)).toBeInTheDocument();
  });
});

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatusChip } from "./StatusChip";

describe("StatusChip", () => {
  it("renders accessible label and icon for every status", () => {
    const cases = [
      { status: "pass" as const, label: "Pass", icon: "✓" },
      { status: "fail" as const, label: "Fail", icon: "✕" },
      { status: "needs_review" as const, label: "Needs review", icon: "!" },
      { status: "skipped" as const, label: "Skipped", icon: "—" },
    ];

    for (const c of cases) {
      const { unmount } = render(<StatusChip status={c.status} />);
      expect(screen.getByText(c.label)).toBeInTheDocument();
      expect(screen.getByText(c.icon)).toBeInTheDocument();
      unmount();
    }
  });
});

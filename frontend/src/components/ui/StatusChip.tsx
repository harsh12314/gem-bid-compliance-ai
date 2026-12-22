export type CheckStatus = "pass" | "fail" | "needs_review" | "skipped";

const STATUS_META: Record<CheckStatus, { label: string; icon: string }> = {
  pass: { label: "Pass", icon: "✓" },
  fail: { label: "Fail", icon: "✕" },
  needs_review: { label: "Needs review", icon: "!" },
  skipped: { label: "Skipped", icon: "—" },
};

export function StatusChip({ status }: { status: CheckStatus }) {
  const meta = STATUS_META[status];
  return (
    <span className={`status-chip status-chip--${status}`}>
      <span aria-hidden="true">{meta.icon}</span>
      <span>{meta.label}</span>
    </span>
  );
}

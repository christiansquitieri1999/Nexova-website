export function LoadingBox({ label = "Loading…" }: { label?: string }) {
  return (
    <div
      role="status"
      className="rounded-xl border border-emerald-200 bg-emerald-50 p-8 text-center font-semibold text-emerald-900"
    >
      {label}
    </div>
  );
}
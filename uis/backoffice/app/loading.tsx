export default function Loading() {
  return (
    <main
      className="mx-auto flex min-h-screen w-full max-w-6xl items-center justify-center px-5 py-10 sm:px-8"
      aria-live="polite"
      aria-label="Loading"
    >
      <div className="flex flex-col items-center gap-4">
        <span className="flex size-10 items-center justify-center rounded-lg bg-emerald-700 text-sm font-bold text-white">
          NX
        </span>
        <div
          className="size-6 animate-spin rounded-full border-2 border-emerald-700 border-t-transparent"
          role="status"
        />
        <p className="text-sm font-medium text-zinc-500">Loading&hellip;</p>
      </div>
    </main>
  );
}
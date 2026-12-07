import Link from "next/link";

export function ErrorAlert({
  message,
  onRetry,
  homeHref = "/",
  homeLabel = "Back to home",
}: {
  message: string;
  onRetry?: () => void;
  homeHref?: string;
  homeLabel?: string;
}) {
  return (
    <div
      role="alert"
      className="rounded-xl border-2 border-red-300 bg-red-50 p-6 text-center"
    >
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="mx-auto mb-3 size-10 text-red-500"
        aria-hidden="true"
      >
        <circle cx="12" cy="12" r="10" />
        <line x1="15" y1="9" x2="9" y2="15" />
        <line x1="9" y1="9" x2="15" y2="15" />
      </svg>
      <p className="text-lg font-semibold text-red-900">{message}</p>
      {onRetry && (
        <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
          <button
            onClick={onRetry}
            className="rounded-md bg-red-700 px-4 py-2 text-sm font-semibold text-white hover:bg-red-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-600/40"
          >
            Retry
          </button>
        </div>
      )}
      <div className="mt-3">
        <Link
          href={homeHref}
          className="text-sm font-medium text-red-900 underline decoration-red-300 underline-offset-2 hover:decoration-red-500"
        >
          {homeLabel}
        </Link>
      </div>
    </div>
  );
}
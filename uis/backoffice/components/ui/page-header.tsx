import Link from "next/link";

export interface PageHeaderProps {
  /** Primary CTA link label (e.g. "Talent Pipeline") */
  primaryHref?: string;
  /** Primary CTA link target */
  primaryLabel?: string;
}

/**
 * Shared page header — the top navigation bar used across all backoffice pages.
 * Displays the Nexova logo and a configurable primary navigation link.
 */
export function PageHeader({
  primaryHref = "/",
  primaryLabel = "Talent Pipeline",
}: PageHeaderProps) {
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-4 lg:px-8">
        <Link
          href="/"
          className="flex items-center gap-3"
          aria-label="Nexova backoffice home"
        >
          <span className="grid size-9 place-items-center rounded-md bg-emerald-700 font-bold text-white">
            N
          </span>
          <span className="font-semibold">
            Nexova{" "}
            <span className="text-xs font-medium uppercase text-emerald-700">
              Backoffice
            </span>
          </span>
        </Link>
        <Link
          href={primaryHref}
          className="text-sm font-semibold text-emerald-800 hover:underline"
        >
          {primaryLabel}
        </Link>
      </div>
    </header>
  );
}
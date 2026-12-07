import Link from "next/link";
import type { ReactNode } from "react";

export interface PageHeroProps {
  /** Breadcrumb / context label (e.g. "Operations · Inventory management") */
  context: string;
  /** Hero heading */
  title: string;
  /** Hero description */
  description: string;
  /** Optional CTA button */
  cta?: {
    href: string;
    label: string;
  };
  /** Extra action elements rendered alongside the CTA */
  children?: ReactNode;
}

/**
 * Shared hero section — gradient background, breadcrumb, title, description and CTA.
 */
export function PageHero({
  context,
  title,
  description,
  cta,
  children,
}: PageHeroProps) {
  return (
    <section className="bg-slate-950 px-5 py-9 text-white sm:px-9">
      <div className="mx-auto max-w-7xl">
        <p className="font-mono text-xs font-semibold uppercase tracking-[0.18em] text-emerald-300">
          {context}
        </p>
        <div className="mt-3 flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <div>
            <h1 className="text-3xl font-bold sm:text-5xl">{title}</h1>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-300">
              {description}
            </p>
          </div>
          {cta && (
            <Link
              href={cta.href}
              className="inline-flex shrink-0 items-center gap-2 rounded-md bg-emerald-600 px-5 py-3 text-sm font-bold text-white transition hover:bg-emerald-700"
            >
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="size-4"
              >
                <path d="M5 12h14" />
                <path d="M12 5l7 7-7 7" />
              </svg>
              {cta.label}
            </Link>
          )}
          {children}
        </div>
      </div>
    </section>
  );
}
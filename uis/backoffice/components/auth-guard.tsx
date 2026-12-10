"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getToken } from "@/lib/auth";
import { track } from "@/lib/telemetry";
import { isPublicBackofficePath } from "@/lib/auth-routes";

/**
 * AuthGuard — a client component that:
 * - Redirects unauthenticated users to /login (unless already on /login or /register).
 * - Redirects authenticated users away from /login and /register to /.
 *
 * Wrap the main layout's children with this component.
 * Do NOT use Next.js middleware — localStorage is not available server-side.
 */
export default function AuthGuard({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [allowed, setAllowed] = useState(false);

  useEffect(() => {
    const token = getToken();
    const isPublic = isPublicBackofficePath(pathname);

    if (!token && !isPublic) {
      // Unauthenticated + protected path → redirect to /login
      const redirectParam =
        pathname !== "/login"
          ? `?redirect=${encodeURIComponent(pathname)}`
          : "";
      router.replace(`/login${redirectParam}`);
    } else if (
      token &&
      (pathname === "/login" || pathname === "/register")
    ) {
      // Already authenticated on login/register → go home
      router.replace("/");
      } else if (!token && isPublic) {
        // Public page, no token — nothing to track
        const frame = window.requestAnimationFrame(() => setAllowed(true));
        return () => window.cancelAnimationFrame(frame);
      } else if (token) {
        // Token is present — check if expired (JWT `exp` claim)
        try {
          const payload = JSON.parse(atob(token.split(".")[1]));
          const exp = payload.exp as number | undefined;
          const userId = (payload.sub ?? payload.id ?? payload.user_id ?? null) as string | null;
          if (exp && Date.now() / 1000 > exp) {
            // Token expired — the backend would return 401 on the next API call,
            // but we can proactively track it.
            track("session_expired", {
              endpoint: pathname,
              user_id: userId,
              token_age_minutes: payload.iat
                ? Math.round((Date.now() / 1000 - (payload.iat as number)) / 60)
                : 0,
            });
          }
        } catch {
          // ignore malformed token
        }
        const frame = window.requestAnimationFrame(() => setAllowed(true));
        return () => window.cancelAnimationFrame(frame);
    } else {
      // Everything is fine
      const frame = window.requestAnimationFrame(() => setAllowed(true));
      return () => window.cancelAnimationFrame(frame);
    }
  }, [router, pathname]);

  if (!allowed) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <p className="text-gray-500">Loading...</p>
      </div>
    );
  }

  return <>{children}</>;
}
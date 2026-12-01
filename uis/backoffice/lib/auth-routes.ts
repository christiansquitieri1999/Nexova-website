const PUBLIC_PATHS = [
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
] as const;

export function isPublicBackofficePath(pathname: string): boolean {
  return PUBLIC_PATHS.some((path) => path === pathname);
}

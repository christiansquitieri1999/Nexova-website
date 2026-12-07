/**
 * Create a human-readable error resolver from a map of raw → human strings.
 * Usage:
 *   const toHuman = buildHumanErrorMap({
 *     "Could not load products": "The product list is temporarily unavailable.",
 *   }, "Something unexpected happened. Please try again or contact support.");
 *   toHuman(rawError); // => human-readable string or fallback
 */
export function buildHumanErrorMap(
  map: Record<string, string>,
  fallback?: string,
): (raw: string) => string {
  return (raw: string): string => {
    for (const [key, human] of Object.entries(map)) {
      if (raw.includes(key)) return human;
    }
    return fallback ?? raw;
  };
}
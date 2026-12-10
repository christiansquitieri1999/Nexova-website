/**
 * Nexova Telemetry Service — frontend capture system.
 *
 * Single public function: `track(eventType, properties)`.
 * All backoffice telemetry goes through this function — never through
 * direct fetch or axios.
 *
 * Architecture:
 *   - Events accumulate in a local memory queue.
 *   - Every BATCH_INTERVAL_MS or when the queue reaches MAX_BATCH_SIZE,
 *     the whole batch is sent in one request.
 *   - On tab close/hide, pending events are flushed via navigator.sendBeacon.
 *   - If the HTTP request fails, the service retries with exponential backoff
 *     up to MAX_RETRIES times. If all retries fail, the batch is discarded
 *     (telemetry data is not critical and must not block the application).
 */

import { getToken } from "@/lib/auth";

// ---------------------------------------------------------------------------
// Configuration
// ---------------------------------------------------------------------------

/** URL of the telemetry ingestion endpoint. Configured via environment variable. */
const TELEMETRY_ENDPOINT =
  process.env.NEXT_PUBLIC_TELEMETRY_ENDPOINT ??
  "http://127.0.0.1:8002/telemetry/events";

/** How often (ms) to flush the queue as a batch, regardless of size. */
const BATCH_INTERVAL_MS = 10_000;

/** Maximum number of events in the queue before an automatic flush. */
const MAX_BATCH_SIZE = 20;

/** Maximum number of retry attempts for a failed send. */
const MAX_RETRIES = 3;

/** Base delay (ms) for exponential backoff. Each retry doubles this. */
const BACKOFF_BASE_MS = 1_000;

/** Schema version of the event envelope — matches event-schemas.json. */
const SCHEMA_VERSION = "1.0.0";

// ---------------------------------------------------------------------------
// Session / User identity helpers
// ---------------------------------------------------------------------------

/**
 * Generate a UUID v4.
 * Uses crypto.randomUUID() where available, with a fallback for older runtimes.
 */
function generateUUID(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  // Fallback: RFC 4122 version 4
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

/**
 * Generate or retrieve the session ID from sessionStorage.
 * A session ID lives for the lifetime of the browser tab.
 */
function getSessionId(): string {
  if (typeof sessionStorage === "undefined") return "ss_unknown";
  try {
    let sid = sessionStorage.getItem("nexova_session_id");
    if (!sid) {
      sid = `sess_${generateUUID().slice(0, 8)}`;
      sessionStorage.setItem("nexova_session_id", sid);
    }
    return sid;
  } catch {
    return "ss_unknown";
  }
}

/**
 * Get the current authenticated user ID from localStorage.
 * Returns null if the user is not authenticated.
 */
function getUserId(): string | null {
  try {
    const token = getToken();
    if (!token) return null;
    // Decode the JWT payload (base64) to extract the user id.
    // JWT format: header.payload.signature
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const payload = JSON.parse(atob(parts[1]));
    return payload.sub ?? payload.id ?? payload.user_id ?? null;
  } catch {
    return null;
  }
}

/**
 * Generate a unique request correlation ID for this batch.
 */
function generateRequestId(): string {
  return `req_${generateUUID().slice(0, 8)}`;
}

// ---------------------------------------------------------------------------
// Queue
// ---------------------------------------------------------------------------

interface QueuedEvent {
  eventId: string;
  timestamp: string;
  sessionId: string;
  userId: string | null;
  event_type: string;
  schemaVersion: string;
  requestId: string;
  source: string;
  severity: string;
  environment: string;
  properties: Record<string, unknown>;
}

let queue: QueuedEvent[] = [];
let flushTimerId: ReturnType<typeof setTimeout> | null = null;
let isFlushing = false;

// Determine the environment once at module load time.
const ENVIRONMENT: string =
  process.env.NODE_ENV === "production"
    ? "production"
    : process.env.NODE_ENV === "test"
      ? "testing"
      : "development";

// ---------------------------------------------------------------------------
// Core: track()
// ---------------------------------------------------------------------------

/**
 * Record a telemetry event.
 *
 * This is the **only** public function of the TelemetryService.
 *
 * @param eventType - The event type in `entity_action` format
 *                    (e.g. "inbound_order_created"). Becomes the envelope
 *                    field `event_type`.
 * @param properties - Event-specific payload. Fields vary by event_type.
 */
export function track(
  eventType: string,
  properties: Record<string, unknown>,
): void {
  const now = new Date().toISOString().replace(/\.\d{3}Z$/, ".000Z");

  const event: QueuedEvent = {
    eventId: generateUUID(),
    timestamp: now,
    sessionId: getSessionId(),
    userId: getUserId(),
    event_type: eventType,
    schemaVersion: SCHEMA_VERSION,
    requestId: generateRequestId(),
    source: "backoffice-ui",
    severity: "info",
    environment: ENVIRONMENT,
    properties,
  };

  queue.push(event);

  // Flush immediately if we hit the max batch size.
  if (queue.length >= MAX_BATCH_SIZE) {
    scheduleFlush(0); // flush now
    return;
  }

  // Start the debounce timer if it is not already running.
  if (flushTimerId === null) {
    flushTimerId = setTimeout(() => {
      flushTimerId = null;
      flushQueue();
    }, BATCH_INTERVAL_MS);
  }
}

// ---------------------------------------------------------------------------
// Flush with retry + backoff
// ---------------------------------------------------------------------------

/**
 * Send the current queue to the telemetry endpoint.
 * If the request fails, retry up to MAX_RETRIES times with exponential backoff.
 * After exhausting retries, the batch is discarded.
 */
async function flushQueue(retryCount = 0): Promise<void> {
  if (queue.length === 0) return;
  if (isFlushing) return;

  const batch = queue;
  queue = [];
  isFlushing = true;

  try {
    const body = JSON.stringify({ events: batch });

    const response = await fetch(TELEMETRY_ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
    });

    if (!response.ok) {
      throw new Error(`Telemetry endpoint returned ${response.status}`);
    }

    // Success — batch delivered.
    isFlushing = false;
    return;
  } catch (error) {
    // Restore events to the front of the queue for retry.
    queue = [...batch, ...queue];

    if (retryCount < MAX_RETRIES) {
      const delay = BACKOFF_BASE_MS * Math.pow(2, retryCount);
      // eslint-disable-next-line no-console
      console.warn(
        `[Telemetry] Send failed (attempt ${retryCount + 1}/${MAX_RETRIES + 1}). ` +
          `Retrying in ${delay}ms.`,
        error instanceof Error ? error.message : "",
      );
      setTimeout(() => flushQueue(retryCount + 1), delay);
    } else {
      // Discard after exhausting retries.
      // eslint-disable-next-line no-console
      console.warn(
        `[Telemetry] Batch discarded after ${MAX_RETRIES + 1} failed attempts.`,
        error instanceof Error ? error.message : "",
      );
      // Remove only the events that we just tried (the ones at the front).
      const discardCount = batch.length;
      queue = queue.slice(discardCount);
    }
  }

  isFlushing = false;
}

/**
 * Schedule an immediate flush (delay=0) or schedule after a delay.
 */
function scheduleFlush(delayMs = BATCH_INTERVAL_MS): void {
  if (flushTimerId !== null) {
    clearTimeout(flushTimerId);
    flushTimerId = null;
  }
  if (delayMs === 0) {
    flushQueue();
  } else {
    flushTimerId = setTimeout(() => {
      flushTimerId = null;
      flushQueue();
    }, delayMs);
  }
}

// ---------------------------------------------------------------------------
// Reliable flush via sendBeacon
// ---------------------------------------------------------------------------

/**
 * Flush the queue using navigator.sendBeacon.
 * This is called on 'visibilitychange' when the tab is being hidden.
 *
 * sendBeacon guarantees delivery even when the page is being torn down,
 * unlike a regular fetch which may be cancelled by the browser.
 */
function flushWithBeacon(): void {
  if (queue.length === 0) return;

  const batch = queue;
  queue = [];

  try {
    const body = JSON.stringify({ events: batch });
    const blob = new Blob([body], { type: "application/json" });
    navigator.sendBeacon(TELEMETRY_ENDPOINT, blob);
  } catch {
    // sendBeacon failed — discard silently (page is closing).
  }
}

// ---------------------------------------------------------------------------
// Lifecycle
// ---------------------------------------------------------------------------

/**
 * Listen for visibility changes.
 * When the tab becomes hidden (user navigates away or closes the tab),
 * flush pending events via sendBeacon for reliable delivery.
 */
if (typeof document !== "undefined") {
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") {
      // Clear any pending timer — we are sending everything now.
      if (flushTimerId !== null) {
        clearTimeout(flushTimerId);
        flushTimerId = null;
      }
      flushWithBeacon();
    }
  });
}

// Export configuration constants for testing / debugging.
export const __TEST__ = {
  BATCH_INTERVAL_MS,
  MAX_BATCH_SIZE,
  MAX_RETRIES,
  SCHEMA_VERSION,
  TELEMETRY_ENDPOINT,
  get queueLength(): number {
    return queue.length;
  },
  resetQueue(): void {
    queue = [];
    if (flushTimerId !== null) {
      clearTimeout(flushTimerId);
      flushTimerId = null;
    }
  },
};
/**
 * Shared API client for the Sane backend.
 *
 * All component code calls through `api<T>(path, init)` — never `fetch()` directly.
 * The client:
 *   - prefixes paths with the configured backend URL
 *   - includes credentials (the sane_session httpOnly cookie)
 *   - normalizes errors into `ApiError` instances (Sane's
 *     `{error, message, hint?, trace_id}` envelope first, FastAPI's
 *     `{detail}` second)
 *   - reports a 401 from a non-auth endpoint to the registered
 *     unauthorized handler, so an expired session ends at /login
 *   - reports a 403 `two_step_setup_required` to the registered two-step
 *     handler, so an admin without two-step lands on the setup section
 *   - in the browser, asks for the screen's language (the `sane_locale`
 *     cookie) so error messages match the page
 *   - returns typed JSON payloads
 */

import { readLocaleCookie } from "@/lib/i18n/locale-cookie";

const BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Auth endpoints answer 401 as part of their normal flow (bad password,
 * no session yet), so they never trigger the unauthorized handler. */
const AUTH_PATH_PREFIX = "/api/v1/auth/";

export interface ApiErrorInfo {
  /** Envelope slug, e.g. `not_found`. */
  code?: string;
  /** Envelope `message`, or the FastAPI `detail` text. */
  message?: string;
  /** Envelope `hint`, when the backend supplied one. */
  hint?: string;
  /** Envelope `trace_id`, for support requests. */
  traceId?: string;
}

export class ApiError extends Error {
  public code?: string;
  public hint?: string;
  public traceId?: string;

  constructor(
    public status: number,
    /** User-facing text: the message, plus the hint when there is one. */
    public detail: string,
    public body?: unknown,
    info: ApiErrorInfo = {},
  ) {
    super(detail);
    this.name = "ApiError";
    this.code = info.code;
    this.hint = info.hint;
    this.traceId = info.traceId;
  }
}

function nonEmptyString(value: unknown): string | undefined {
  return typeof value === "string" && value.trim() !== "" ? value : undefined;
}

/** Renders FastAPI's `detail`: a string, or a 422 list of `{loc, msg}`. */
function formatDetail(detail: unknown): string | undefined {
  if (typeof detail === "string") return nonEmptyString(detail);
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (!item || typeof item !== "object") return undefined;
        const { loc, msg } = item as { loc?: unknown; msg?: unknown };
        const text = nonEmptyString(msg);
        if (!text) return undefined;
        const where = Array.isArray(loc)
          ? loc.filter((part, i) => !(i === 0 && part === "body")).join(".")
          : "";
        return where ? `${where}: ${text}` : text;
      })
      .filter((part): part is string => Boolean(part));
    return parts.length ? parts.join("; ") : undefined;
  }
  if (detail && typeof detail === "object") {
    return nonEmptyString((detail as { message?: unknown }).message);
  }
  return undefined;
}

/**
 * Turns an error response body into user-facing text plus envelope fields.
 * Order: envelope `message` (+ `hint`), then `detail`, then the status text,
 * then a generic "Request failed (status)".
 */
export function parseErrorBody(
  payload: unknown,
  status: number,
  statusText = "",
): { detail: string; info: ApiErrorInfo } {
  const body =
    payload && typeof payload === "object" ? (payload as Record<string, unknown>) : {};

  const info: ApiErrorInfo = {
    code: nonEmptyString(body.error),
    hint: nonEmptyString(body.hint),
    traceId: nonEmptyString(body.trace_id),
  };
  info.message = nonEmptyString(body.message) ?? formatDetail(body.detail);

  let detail = info.message ?? nonEmptyString(statusText) ?? `Request failed (${status})`;
  if (info.hint) {
    detail = `${detail.replace(/[.\s]+$/, "")}. ${info.hint}`;
  }
  return { detail, info };
}

type UnauthorizedHandler = (path: string) => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;

/** Registers the callback run when a non-auth request answers 401. */
export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler;
}

/** Error code of an admin-only route refusing an admin without two-step sign-in. */
export const TWO_STEP_SETUP_REQUIRED = "two_step_setup_required";

type TwoStepSetupHandler = (path: string) => void;
let twoStepSetupHandler: TwoStepSetupHandler | null = null;

/**
 * Registers the callback run when an admin-only route answers
 * `two_step_setup_required`: the screens send the admin to turn two-step on.
 */
export function setTwoStepSetupHandler(handler: TwoStepSetupHandler | null): void {
  twoStepSetupHandler = handler;
}

function isAuthPath(path: string): boolean {
  const pathname = path.startsWith("http") ? new URL(path).pathname : path;
  return pathname.startsWith(AUTH_PATH_PREFIX);
}

export interface ApiOptions extends Omit<RequestInit, "body"> {
  /**
   * JSON-serializable request body, or a `FormData` (a file upload), which
   * is sent as multipart with the browser's own boundary.
   */
  body?: unknown;
}

export async function api<T = unknown>(
  path: string,
  { body, headers, ...init }: ApiOptions = {},
): Promise<T> {
  const url = path.startsWith("http") ? path : `${BASE_URL}${path}`;
  const locale = readLocaleCookie();
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  const response = await fetch(url, {
    ...init,
    credentials: "include",
    headers: {
      // A FormData body sets its own multipart Content-Type and boundary.
      ...(isForm ? {} : { "Content-Type": "application/json" }),
      Accept: "application/json",
      ...(locale ? { "Accept-Language": locale } : {}),
      ...headers,
    },
    body: isForm ? body : body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const payload = await response.json().catch(() => ({}));

  if (!response.ok) {
    const { detail, info } = parseErrorBody(payload, response.status, response.statusText);
    if (response.status === 401 && !isAuthPath(path)) {
      unauthorizedHandler?.(path);
    }
    if (response.status === 403 && info.code === TWO_STEP_SETUP_REQUIRED) {
      twoStepSetupHandler?.(path);
    }
    throw new ApiError(response.status, detail, payload, info);
  }

  return payload as T;
}

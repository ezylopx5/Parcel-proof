"use client";

import { clearAuth, getAuth } from "./auth";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

type Options = Omit<RequestInit, "body"> & { json?: unknown; body?: BodyInit };

/** Calls the FastAPI backend through the Next.js /api rewrite. Throws ApiError with the server's code. */
export async function api<T>(path: string, opts: Options = {}): Promise<T> {
  const auth = getAuth();
  const headers = new Headers(opts.headers);
  if (auth) headers.set("Authorization", `Bearer ${auth.token}`);
  let body = opts.body;
  if (opts.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(opts.json);
  }
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { ...opts, headers, body, cache: "no-store" });
  } catch {
    throw new ApiError(0, "network", "Can't reach ParcelProof. Check that this phone is on the same Wi-Fi.");
  }
  if (res.status === 401 && auth) clearAuth(); // useAuth sees the change and sends the user to /login
  if (!res.ok) {
    let code = "http_error";
    let message = `Request failed (${res.status})`;
    try {
      const data = (await res.json()) as { error?: { code: string; message: string } };
      if (data.error) ({ code, message } = data.error);
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, code, message);
  }
  return (await res.json()) as T;
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.message;
  if (e instanceof Error) return e.message;
  return "Something went wrong.";
}

export type TokenProvider = () => Promise<string | null>;

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ||
  "http://localhost:8000";

export async function requestJson<T>(
  tokenProvider: TokenProvider,
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const token = await tokenProvider();
  if (!token) throw new ApiError("Your session has expired. Please sign in again.", 401);

  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Could not reach the timetable API. Check that FastAPI is running.", 0);
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      (payload && typeof payload.detail === "string" && payload.detail) ||
      `The API request failed (${response.status}).`;
    throw new ApiError(message, response.status);
  }
  return payload as T;
}

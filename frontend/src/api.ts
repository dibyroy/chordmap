export class RequestError extends Error {
  constructor(
    message: string,
    readonly retryable = false,
  ) {
    super(message);
  }
}

function failure(status: number) {
  if (status === 413)
    return new RequestError(
      "This upload is too large for the server. Try a smaller file or run ChordMap locally.",
    );
  if (status === 401 || status === 403)
    return new RequestError(
      "Access to ChordMap was denied. Reopen the app and sign in if prompted.",
    );
  if (status === 429)
    return new RequestError(
      "Too many requests. Wait a moment and try again.",
      true,
    );
  if (status === 408 || status === 504)
    return new RequestError(
      "The server took too long to respond. Check your connection and try again.",
      true,
    );
  if (!status || status === 502 || status === 503)
    return new RequestError(
      "Can’t reach ChordMap. Check that the server or preview is running, then try again.",
      true,
    );
  if (status >= 500)
    return new RequestError(
      `ChordMap encountered a server error (HTTP ${status}). Try again in a moment.`,
      true,
    );
  if (status >= 400)
    return new RequestError(
      `Request rejected (HTTP ${status}). Check your input and try again.`,
    );
  return new RequestError(
    "The server sent an unexpected response. Check that the preview is running and try again.",
    true,
  );
}

// Proxies may return plain text, a sign-in page or an empty body. Only show
// a message from a structured API error, never raw gateway output.
export async function requestJson(url: string, options?: RequestInit) {
  let response: Response;
  try {
    response = await fetch(url, options);
  } catch {
    throw failure(0);
  }
  const type = response.headers
    .get("content-type")
    ?.split(";")[0]
    .trim()
    .toLowerCase();
  if (type !== "application/json" && !type?.endsWith("+json"))
    throw failure(response.status);
  let result;
  try {
    result = await response.json();
  } catch {
    throw failure(response.status);
  }
  if (!response.ok) {
    if (typeof result?.detail === "string" && result.detail.trim())
      throw new RequestError(result.detail, response.status >= 500);
    throw failure(response.status);
  }
  if (!result || typeof result !== "object") throw failure(response.status);
  return result;
}

export async function api(path = "", method = "GET", body?: FormData | object) {
  const result = await requestJson("/api/songs" + path, {
    method,
    headers:
      body instanceof FormData ? {} : { "Content-Type": "application/json" },
    body: body instanceof FormData ? body : JSON.stringify(body),
  });
  if (body instanceof FormData && (typeof result.id !== "string" || !result.id))
    throw failure(200);
  return result;
}

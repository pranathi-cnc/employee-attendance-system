
const configuredApiUrl = import.meta.env.VITE_API_URL?.trim();

const API_URL =
  configuredApiUrl ||
  (window.location.hostname.endsWith("ngrok-free.dev")
    ? ""
    : `${window.location.protocol}//${window.location.hostname}:8000`);

export async function api(path, { token, ...options } = {}) {
  const headers = new Headers(options.headers || {});

  if (token) headers.set("Authorization", `Bearer ${token}`);

  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
    options.body = JSON.stringify(options.body);
  }

  let response;

  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new Error(
      `Cannot reach the API at ${API_URL || window.location.origin}. Start the backend and verify it is accessible.`
    );
  }

  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const detail = Array.isArray(data?.detail)
      ? data.detail.map((item) => item.msg).filter(Boolean).join(", ")
      : data?.detail;

    const error = new Error(detail || `Request failed (${response.status})`);
    error.status = response.status;
    throw error;
  }

  if (response.status === 204) return null;

  const contentType = response.headers.get("content-type") || "";

  return contentType.includes("application/json")
    ? response.json()
    : response.blob();
}

export { API_URL };


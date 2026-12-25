const configuredApiOrigin = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

export function apiUrl(path: string): string {
  if (import.meta.env.PROD) {
    if (!configuredApiOrigin) {
      throw new Error("VITE_API_BASE_URL must be set to the hosted backend HTTPS origin.");
    }
    const origin = new URL(configuredApiOrigin);
    if (
      origin.protocol !== "https:"
      || origin.hostname === "localhost"
      || origin.hostname === "127.0.0.1"
      || origin.hostname === "::1"
    ) {
      throw new Error("The hosted backend URL must use HTTPS and cannot point to localhost.");
    }
  }
  return `${configuredApiOrigin}${path.startsWith("/") ? path : `/${path}`}`;
}

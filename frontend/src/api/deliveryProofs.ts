import { apiUrl } from "./apiUrl";

export interface DeliveryProof {
  id: string;
  shipment_id: string;
  note: string | null;
  file_name: string;
  submitted_by: string | null;
  submitted_at: string;
  status: "pending" | "verified" | "rejected";
  review_note: string | null;
  reviewed_at: string | null;
}

async function request<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(apiUrl(`/api/delivery-proofs${path}`), { ...init, headers });
  } catch {
    throw new Error("Cannot reach the server. Check that the backend is running.");
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json() as { detail?: string };
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // Keep the HTTP status message when the server does not return JSON.
    }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function listDeliveryProofs(token: string): Promise<DeliveryProof[]> {
  return request("", token);
}

export function submitDeliveryProof(
  token: string,
  shipmentId: string,
  note: string,
  file: File,
): Promise<DeliveryProof> {
  const form = new FormData();
  form.set("shipment_id", shipmentId);
  form.set("note", note);
  form.set("file", file);
  return request("", token, { method: "POST", body: form });
}

export function reviewDeliveryProof(
  token: string,
  proofId: string,
  decision: "verify" | "reject",
  note: string,
): Promise<DeliveryProof> {
  return request(`/${encodeURIComponent(proofId)}/review`, token, {
    method: "POST",
    body: JSON.stringify({ decision, note: note || null }),
  });
}

export async function downloadDeliveryProof(token: string, proofId: string): Promise<Blob> {
  const response = await fetch(apiUrl(`/api/delivery-proofs/${encodeURIComponent(proofId)}/file`), {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json() as { detail?: string };
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // Keep the HTTP status message when the server does not return JSON.
    }
    throw new Error(message);
  }
  return response.blob();
}

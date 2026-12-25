import { useEffect, useState } from "react";
import { api } from "../api/client";
import {
  downloadDeliveryProof,
  listDeliveryProofs,
  reviewDeliveryProof,
  type DeliveryProof,
} from "../api/deliveryProofs";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";
import { readJson, writeJson } from "../lib/storage";

const KEY = "of_delivery_proofs";

export function StaffVerificationPage() {
  usePageTitle("Verify deliveries");
  const { token } = useAuth();
  const [records, setRecords] = useState<DeliveryProof[]>(() => readJson<DeliveryProof[]>(KEY, []));
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  const refresh = async () => {
    if (api.mode !== "http" || !token) return;
    setError("");
    try {
      setRecords(await listDeliveryProofs(token));
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Unable to load delivery proofs.");
    }
  };

  useEffect(() => {
    if (api.mode !== "http" || !token) return;
    let active = true;
    void listDeliveryProofs(token).then((items) => {
      if (active) setRecords(items);
    }).catch((loadError: unknown) => {
      if (active) setError(loadError instanceof Error ? loadError.message : "Unable to load delivery proofs.");
    });
    return () => { active = false; };
  }, [token]);

  const review = async (record: DeliveryProof, decision: "verify" | "reject") => {
    const note = notes[record.id]?.trim() ?? "";
    if (decision === "reject" && !note) {
      setError("Enter a reason before rejecting delivery proof.");
      return;
    }
    setBusy(record.id);
    setError("");
    try {
      if (api.mode === "http") {
        if (!token) return;
        const updated = await reviewDeliveryProof(token, record.id, decision, note);
        setRecords((items) => items.map((item) => item.id === record.id ? updated : item));
      } else {
        const updated = {
          ...record,
          status: decision === "verify" ? "verified" as const : "rejected" as const,
          review_note: note || null,
          reviewed_at: new Date().toISOString(),
        };
        const next = records.map((item) => item.id === record.id ? updated : item);
        setRecords(next);
        writeJson(KEY, next);
      }
    } catch (reviewError) {
      setError(reviewError instanceof Error ? reviewError.message : "Unable to review delivery proof.");
    } finally {
      setBusy("");
    }
  };

  const download = async (record: DeliveryProof) => {
    if (!token || api.mode !== "http") return;
    try {
      const blob = await downloadDeliveryProof(token, record.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = record.file_name;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (downloadError) {
      setError(downloadError instanceof Error ? downloadError.message : "Unable to download delivery proof.");
    }
  };

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <span className="eyebrow">Staff portal</span>
          <h1>Delivery verification</h1>
          <p className="muted">
            {api.mode === "mock"
              ? "Demo review is stored in this browser only."
              : "Review submitted evidence manually. Approval marks the shipment delivered; it does not independently authenticate the document."}
          </p>
        </div>
        {api.mode === "http" && <Button onClick={() => void refresh()}>Refresh queue</Button>}
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      <Card title="Proof queue">
        {records.length === 0 ? <p className="muted">No delivery proof is waiting.</p> : (
          <div className="table-scroll">
            <table className="table">
              <thead><tr><th>Shipment</th><th>Driver</th><th>Proof</th><th>Note</th><th>Status</th><th>Review note</th><th>Action</th></tr></thead>
              <tbody>{records.map((record) => (
                <tr key={record.id}>
                  <td>{record.shipment_id}</td>
                  <td>{record.submitted_by ?? "-"}</td>
                  <td>{api.mode === "http" ? <Button small onClick={() => void download(record)}>{record.file_name}</Button> : record.file_name}</td>
                  <td>{record.note || "-"}</td>
                  <td><span className={`badge ${record.status === "verified" ? "badge--info" : record.status === "rejected" ? "badge--rejected" : "badge--demo"}`}>{record.status}</span></td>
                  <td>
                    {record.status === "pending"
                      ? <textarea className="field__control textarea" rows={2} maxLength={1000} aria-label={`Review note for ${record.shipment_id}`} value={notes[record.id] ?? ""} onChange={(event) => setNotes((current) => ({ ...current, [record.id]: event.target.value }))} />
                      : record.review_note || "-"}
                  </td>
                  <td>{record.status === "pending" ? (
                    <div className="row">
                      <Button small disabled={busy === record.id} onClick={() => void review(record, "verify")}>Verify</Button>
                      <Button small variant="danger" disabled={busy === record.id} onClick={() => void review(record, "reject")}>Reject</Button>
                    </div>
                  ) : "-"}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

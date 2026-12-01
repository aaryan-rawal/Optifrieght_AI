import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import { downloadDeliveryProof, listDeliveryProofs, submitDeliveryProof, type DeliveryProof } from "../api/deliveryProofs";
import type { Shipment } from "../api/types";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";
import { readJson, writeJson } from "../lib/storage";

export function DeliveryProofPage() {
  usePageTitle("Delivery proof");
  const { user, token } = useAuth();
  const key = "of_delivery_proofs";
  const [shipmentId, setShipmentId] = useState("");
  const [note, setNote] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [records, setRecords] = useState<DeliveryProof[]>(() => readJson<DeliveryProof[]>(key, []));
  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (api.mode !== "http" || !token || user?.role !== "driver") return;
    let active = true;
    void listDeliveryProofs(token).then((items) => {
      if (active) setRecords(items);
    }).catch((loadError: unknown) => {
      if (active) setError(loadError instanceof Error ? loadError.message : "Unable to load delivery proofs.");
    });
    return () => { active = false; };
  }, [token, user?.role]);

  useEffect(() => {
    if (!token || user?.role !== "driver") return;
    let active = true;
    void api.listShipments(token).then((items) => {
      if (active) setShipments(items.filter((item) => item.status === "in_transit"));
    }).catch((loadError: unknown) => {
      if (active) setError(loadError instanceof Error ? loadError.message : "Unable to load assigned shipments.");
    });
    return () => { active = false; };
  }, [token, user?.role]);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!shipmentId.trim() || !file || !token) return;
    const form = event.currentTarget;
    setBusy(true);
    setError("");
    try {
      if (api.mode === "http") {
        const record = await submitDeliveryProof(token, shipmentId.trim(), note.trim(), file);
        setRecords((items) => [record, ...items]);
      } else {
        const record: DeliveryProof = {
          id: `proof-${Date.now()}`,
          shipment_id: shipmentId.trim(),
          note: note.trim() || null,
          file_name: file.name,
          submitted_by: user?.name ?? "Demo driver",
          submitted_at: new Date().toISOString(),
          status: "pending",
          review_note: null,
          reviewed_at: null,
        };
        const next = [record, ...records];
        setRecords(next);
        writeJson(key, next);
      }
      setShipmentId("");
      setNote("");
      setFile(null);
      form.reset();
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "Unable to submit delivery proof.");
    } finally {
      setBusy(false);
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

  if (user?.role !== "driver") {
    return <main className="page"><h1>Delivery proof</h1><p className="banner banner--warn">A signed-in driver account is required to submit delivery proof.</p></main>;
  }

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <span className="eyebrow">Driver portal</span>
          <h1>Delivery proof</h1>
        </div>
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      <Card title="Submit proof">
        <form className="stack" onSubmit={submit}>
          {shipments.length > 0 && (
            <label className="field">
              <span className="field__label">Your in-transit shipments</span>
              <select className="field__control" value={shipmentId} onChange={(event) => setShipmentId(event.target.value)}>
                <option value="">Select a shipment</option>
                {shipments.map((shipment) => (
                  <option key={shipment.id} value={shipment.id}>{shipment.route_name} · {shipment.id}</option>
                ))}
              </select>
            </label>
          )}
          <TextField label="Assigned shipment ID" value={shipmentId} onChange={(e) => setShipmentId(e.target.value)} />
          <TextField label="Delivery note" value={note} onChange={(e) => setNote(e.target.value)} />
          <label className="field">
            <span className="field__label">Proof image or PDF</span>
            <input
              className="field__control"
              type="file"
              accept="image/jpeg,image/png,application/pdf,.jpg,.jpeg,.png,.pdf"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            <span className="field__hint">
              {api.mode === "mock"
                ? "Demo mode stores file metadata only; uploaded files are not retained."
                : "PDF, JPG and PNG files are stored privately and remain unverified until staff review."}
            </span>
          </label>
          <Button type="submit" variant="primary" disabled={busy || !shipmentId.trim() || !file}>
            {busy ? "Submitting…" : "Submit for verification"}
          </Button>
        </form>
      </Card>
      <Card title="Recent submissions">
        {records.length === 0 ? <p className="muted">No proof has been submitted.</p> : (
          <div className="table-scroll">
            <table className="table">
              <thead><tr><th>Shipment</th><th>File</th><th>Status</th><th>Submitted</th><th>Action</th></tr></thead>
              <tbody>{records.map((record) => (
                <tr key={record.id}>
                  <td>{record.shipment_id}</td>
                  <td>{record.file_name}</td>
                  <td><span className={`badge ${record.status === "verified" ? "badge--info" : "badge--demo"}`}>{record.status}</span></td>
                  <td>{new Date(record.submitted_at).toLocaleString()}</td>
                  <td>{api.mode === "http" && <Button small onClick={() => void download(record)}>Download</Button>}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

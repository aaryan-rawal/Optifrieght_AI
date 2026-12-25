import { useState, type FormEvent } from "react";
import { useAuth } from "../auth/AuthProvider";
import type { Place } from "../api/types";
import { useAddManualCargo, useDeleteManualCargo, useImportManualCargoCsv, useManualCargo } from "../hooks/useApiData";
import { api } from "../api/client";
import { apiUrl } from "../api/apiUrl";
import { localInputToIso } from "../lib/datetime";
import { formatInr, formatKg } from "../lib/format";
import { CARGO_CATEGORIES, HUB_OPTIONS } from "../lib/reference";
import { manualProblems, parsePoint, type ManualDraft, type ManualErrors, type PlaceDraft } from "../lib/validate";
import { Button } from "./ui/Button";
import { SelectField, TextField } from "./ui/Field";

const emptyPlace: PlaceDraft = { hub: "", name: "", lat: "", lng: "" };
const emptyDraft: ManualDraft = {
  title: "",
  category: "",
  weight: "",
  rate: "",
  pickup: emptyPlace,
  drop: emptyPlace,
  windowStart: "",
  windowEnd: "",
};

function PlaceInput({
  label,
  value,
  error,
  onChange,
}: {
  label: string;
  value: PlaceDraft;
  error?: string | null;
  onChange: (next: PlaceDraft) => void;
}) {
  const choose = (hub: string) => {
    if (hub === "" || hub === "custom") {
      onChange({ ...emptyPlace, hub });
      return;
    }
    const found = HUB_OPTIONS.find((h) => h.id === hub);
    if (found) onChange({ hub, name: found.name, lat: String(found.lat), lng: String(found.lng) });
  };
  return (
    <div className="stack" style={{ gap: "0.5rem" }}>
      <SelectField label={label} value={value.hub} error={error} onChange={(e) => choose(e.target.value)}>
        <option value="">Choose a place…</option>
        {HUB_OPTIONS.map((h) => (
          <option key={h.id} value={h.id}>
            {h.name}
          </option>
        ))}
        <option value="custom">Enter a complete address</option>
      </SelectField>
      {value.hub === "custom" && (
        <div className="grid-3">
          <TextField
            label={label === "Pickup" ? "Complete pickup address" : "Complete delivery address"}
            hint="Include street/house/locality, city, state and PIN/postal code."
            value={value.name}
            onChange={(e) => onChange({ ...value, name: e.target.value })}
          />
        </div>
      )}
    </div>
  );
}

function toPlace(draft: PlaceDraft): Place {
  const point = parsePoint(draft);
  return { name: draft.name.trim() || "Custom place", lat: point?.lat ?? 0, lng: point?.lng ?? 0 };
}

/** Manual listings. Their road distances cannot be verified in demo mode, so they show as unverified. */
export function ManualCargoForm() {
  const [draft, setDraft] = useState<ManualDraft>(emptyDraft);
  const [errors, setErrors] = useState<ManualErrors>({});
  const [saved, setSaved] = useState(false);
  const [listingSearch, setListingSearch] = useState("");
  const [listingStatus, setListingStatus] = useState<"all" | "active" | "expired">("all");
  const [listingSort, setListingSort] = useState<"newest" | "az" | "za">("newest");
  const [hazardous, setHazardous] = useState(false);
  const [hazardDescription, setHazardDescription] = useState("");
  const [safetyEvidence, setSafetyEvidence] = useState<File | null>(null);
  const [foodStorageType, setFoodStorageType] = useState<"not_food" | "non_refrigerated" | "refrigerated">("not_food");
  const [packageCount, setPackageCount] = useState("");
  const [lengthM, setLengthM] = useState("");
  const [widthM, setWidthM] = useState("");
  const [heightM, setHeightM] = useState("");
  const [volumeM3, setVolumeM3] = useState("");
  const [requiredVehicleType, setRequiredVehicleType] = useState("");
  const [specialHandling, setSpecialHandling] = useState("");
  const [loadingMinutes, setLoadingMinutes] = useState("");
  const [unloadingMinutes, setUnloadingMinutes] = useState("");
  const [waitingMinutes, setWaitingMinutes] = useState("");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvInputKey, setCsvInputKey] = useState(0);
  const { token } = useAuth();
  const add = useAddManualCargo();
  const importCsv = useImportManualCargoCsv();
  const remove = useDeleteManualCargo();
  const list = useManualCargo();

  const submitCsvImport = (event: FormEvent) => {
    event.preventDefault();
    if (csvFile) {
      importCsv.mutate(csvFile, {
        onSuccess: () => {
          setCsvFile(null);
          setCsvInputKey((key) => key + 1);
        },
      });
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSaved(false);
    const found = manualProblems(draft);
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    add.mutate(
      {
        title: draft.title.trim(),
        category: draft.category,
        weight_kg: Number(draft.weight),
        rate_inr: draft.rate.trim() === "" ? null : Number(draft.rate),
        pickup: toPlace(draft.pickup),
        drop: toPlace(draft.drop),
        pickup_address: draft.pickup.hub === "custom" ? draft.pickup.name.trim() : undefined,
        drop_address: draft.drop.hub === "custom" ? draft.drop.name.trim() : undefined,
        pickup_window_start: localInputToIso(draft.windowStart),
        pickup_window_end: localInputToIso(draft.windowEnd),
        hazardous, hazardous_description: hazardous ? hazardDescription : null,
        food_storage_type: foodStorageType,
        package_count: packageCount.trim() ? Number(packageCount) : null,
        cargo_dimensions: (lengthM || widthM || heightM) ? { length_m: Number(lengthM || 0), width_m: Number(widthM || 0), height_m: Number(heightM || 0) } : null,
        volume_m3: volumeM3.trim() ? Number(volumeM3) : null,
        required_vehicle_type: requiredVehicleType || null,
        special_handling: specialHandling.trim() || null,
        loading_minutes: loadingMinutes.trim() ? Number(loadingMinutes) : null,
        unloading_minutes: unloadingMinutes.trim() ? Number(unloadingMinutes) : null,
        waiting_minutes: waitingMinutes.trim() ? Number(waitingMinutes) : null,
      },
      {
        onSuccess: async (created) => {
          if (hazardous && safetyEvidence && token) { const form = new FormData(); form.append("file", safetyEvidence); const response = await fetch(apiUrl(`/api/documents/cargo/${created.id}/hazardous-safety`), { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: form }); const body = await response.json(); if (!response.ok) throw new Error(body.detail || "Could not upload hazardous cargo safety evidence."); }
          setDraft(emptyDraft); setHazardous(false); setHazardDescription(""); setSafetyEvidence(null);
          setFoodStorageType("not_food"); setPackageCount(""); setLengthM(""); setWidthM(""); setHeightM(""); setVolumeM3("");
          setRequiredVehicleType(""); setSpecialHandling(""); setLoadingMinutes(""); setUnloadingMinutes(""); setWaitingMinutes("");
          setSaved(true);
        },
      },
    );
  };

  return (
    <div className="stack">
      <form className="stack" onSubmit={submit} noValidate aria-label="Add your own cargo listing">
        <TextField label="Load description" value={draft.title} error={errors.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
        <SelectField label="Cargo category" value={draft.category} error={errors.category} onChange={(e) => setDraft({ ...draft, category: e.target.value })}>
          <option value="">Choose…</option>
          {CARGO_CATEGORIES.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </SelectField>
        <div className="grid-2">
          <TextField label="Weight (kg)" type="number" min={0} value={draft.weight} error={errors.weight} onChange={(e) => setDraft({ ...draft, weight: e.target.value })} />
          <TextField label="Payment (₹, optional)" type="number" min={0} value={draft.rate} error={errors.rate} onChange={(e) => setDraft({ ...draft, rate: e.target.value })} />
        </div>
        <div className="grid-2">
          <TextField label="Number of packages / units (optional)" type="number" min={1} value={packageCount} onChange={(e) => setPackageCount(e.target.value)} />
          <TextField label="Cargo volume (m³, optional)" type="number" min={0.01} step="0.01" value={volumeM3} onChange={(e) => setVolumeM3(e.target.value)} />
        </div>
        <div className="stack">
          <SelectField label="Food storage classification" value={foodStorageType} onChange={(e) => setFoodStorageType(e.target.value as typeof foodStorageType)}>
            <option value="not_food">Not a food item</option>
            <option value="non_refrigerated">Food item — non-refrigerated</option>
            <option value="refrigerated">Food item — refrigerated</option>
          </SelectField>
          <p className="field__hint">Listing validity: non-refrigerated food = 12 hours; refrigerated food and all non-food cargo = 24 hours. The server sets and enforces the expiry time.</p>
        </div>
        <h3>Cargo dimensions (metres, optional)</h3>
        <div className="grid-3">
          <TextField label="Length" type="number" min={0} step="0.01" value={lengthM} onChange={(e) => setLengthM(e.target.value)} />
          <TextField label="Width" type="number" min={0} step="0.01" value={widthM} onChange={(e) => setWidthM(e.target.value)} />
          <TextField label="Height" type="number" min={0} step="0.01" value={heightM} onChange={(e) => setHeightM(e.target.value)} />
        </div>
        <div className="grid-2">
          <TextField label="Required vehicle type (optional)" value={requiredVehicleType} onChange={(e) => setRequiredVehicleType(e.target.value)} />
          <TextField label="Special handling requirements (optional)" value={specialHandling} onChange={(e) => setSpecialHandling(e.target.value)} />
        </div>
        <PlaceInput label="Pickup" value={draft.pickup} error={errors.pickup} onChange={(pickup) => setDraft({ ...draft, pickup })} />
        <PlaceInput label="Drop" value={draft.drop} error={errors.drop} onChange={(drop) => setDraft({ ...draft, drop })} />
        <div className="stack">
          <label className="row" style={{ alignItems: "center", gap: "0.6rem" }}><input type="checkbox" checked={hazardous} onChange={e=>setHazardous(e.target.checked)} /> <strong>Hazardous cargo</strong></label>
          {hazardous && <div className="stack"><TextField label="Hazard classification / handling details" value={hazardDescription} onChange={e=>setHazardDescription(e.target.value)} /><label className="field"><span className="field__label">Vehicle securement / safety evidence (PDF/JPG/JPEG/PNG)</span><input className="input" type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={e=>setSafetyEvidence(e.target.files?.[0] ?? null)} /></label><p className="field__hint">Evidence is uploaded as unverified company-supplied documentation. It does not replace statutory hazardous-goods checks.</p></div>}
        </div>
        <div className="grid-2">
          <TextField label="Pickup window opens (optional)" type="datetime-local" value={draft.windowStart} onChange={(e) => setDraft({ ...draft, windowStart: e.target.value })} />
          <TextField label="Pickup window closes (optional)" type="datetime-local" value={draft.windowEnd} error={errors.window} onChange={(e) => setDraft({ ...draft, windowEnd: e.target.value })} />
        </div>
        <div className="grid-3">
          <TextField label="Loading time (minutes)" type="number" min={0} value={loadingMinutes} onChange={(e) => setLoadingMinutes(e.target.value)} />
          <TextField label="Unloading time (minutes)" type="number" min={0} value={unloadingMinutes} onChange={(e) => setUnloadingMinutes(e.target.value)} />
          <TextField label="Waiting time (minutes)" type="number" min={0} value={waitingMinutes} onChange={(e) => setWaitingMinutes(e.target.value)} />
        </div>
        {add.isError && (
          <p className="form-error" role="alert">
            {add.error instanceof Error ? add.error.message : "Could not save the listing."}
          </p>
        )}
        {saved && (
          <p className="banner banner--info" role="status">
            Listing saved. Run the search again to include it. It will show as unverified until a routing engine checks its distances.
          </p>
        )}
        <Button type="submit" variant="ink" disabled={add.isPending}>
          {add.isPending ? "Saving…" : "Add listing"}
        </Button>
      </form>

      <section className="stack" aria-labelledby="csv-import-heading">
        <h3 id="csv-import-heading">Import client-provided CSV</h3>
        {api.mode === "http" ? (
          <>
            <p className="field__hint">Imports up to 1,000 validated rows from a UTF-8 CSV. Every row must have a stable source_record_id. Imported listings remain client-provided and unverified; unsupported or duplicate rows are reported without echoing their contents.</p>
            <form className="row" onSubmit={submitCsvImport}>
              <label className="field">
                <span className="field__label">Cargo CSV file (maximum 5 MB)</span>
                <input key={csvInputKey} className="input" type="file" accept=".csv,text/csv" onChange={event=>setCsvFile(event.target.files?.[0] ?? null)} />
              </label>
              <Button type="submit" disabled={!csvFile || importCsv.isPending}>{importCsv.isPending ? "Importing…" : "Import CSV"}</Button>
            </form>
            {importCsv.isError && <p className="form-error" role="alert">{importCsv.error instanceof Error ? importCsv.error.message : "Could not import cargo CSV."}</p>}
            {importCsv.data && <div className="banner banner--info" role="status">
              Imported {importCsv.data.accepted_count} listing(s). Source SHA-256: {importCsv.data.source_file_sha256.slice(0, 12)}.
              {importCsv.data.rejected.length > 0 && <ul>{importCsv.data.rejected.map((item, index)=><li key={`${item.row_number}-${index}`}>Row {item.row_number}: {item.reason}{item.fields?.length ? ` (${item.fields.join(", ")})` : ""}</li>)}</ul>}
            </div>}
          </>
        ) : (
          <p className="banner banner--demo">CSV import requires server-backed mode. Mock-mode listings are local demonstration data only.</p>
        )}
      </section>

      {list.data && list.data.length > 0 && (
        <div className="stack">
          <h3>Your listings ({list.data.length})</h3>
          <div className="grid-3">
            <TextField label="Search cargo, category or route" value={listingSearch} onChange={(e) => setListingSearch(e.target.value)} />
            <SelectField label="Listing status" value={listingStatus} onChange={(e) => setListingStatus(e.target.value as typeof listingStatus)}>
              <option value="all">All listings</option><option value="active">Active</option><option value="expired">Expired</option>
            </SelectField>
            <SelectField label="Sort listings" value={listingSort} onChange={(e) => setListingSort(e.target.value as typeof listingSort)}>
              <option value="newest">Newest first</option><option value="az">Name A–Z</option><option value="za">Name Z–A</option>
            </SelectField>
          </div>
          {(() => {
            const now = Date.now();
            const filtered = list.data.filter((m) => {
              const expired = m.listing_status === "expired" || (!!m.expires_at && Date.parse(m.expires_at) <= now);
              const haystack = `${m.title} ${m.category} ${m.pickup.name} ${m.drop.name}`.toLocaleLowerCase();
              return haystack.includes(listingSearch.trim().toLocaleLowerCase()) && (listingStatus === "all" || (listingStatus === "expired" ? expired : !expired));
            }).sort((a, b) => listingSort === "newest" ? Date.parse(b.created_at) - Date.parse(a.created_at) : listingSort === "az" ? a.title.localeCompare(b.title) : b.title.localeCompare(a.title));
            return filtered.length ? <ul className="checks">{filtered.map((m) => {
              const expired = m.listing_status === "expired" || (!!m.expires_at && Date.parse(m.expires_at) <= now);
              return <li className="checks__item" key={m.id} style={{ gridTemplateColumns: "1fr auto" }}>
                <div><span className="checks__label">{m.title}</span><p className="small muted">{formatKg(m.weight_kg)} · {formatInr(m.rate_inr)} · {m.pickup.name} → {m.drop.name}<br />{m.source_type === "csv_import" ? "Client CSV import · unverified" : "Client-entered"} · {m.food_storage_type === "non_refrigerated" ? "12-hour validity" : "24-hour validity"} · {expired ? "Expired" : `Expires ${m.expires_at ? new Date(m.expires_at).toLocaleString() : "after publication"}`}</p></div>
                <Button small variant="danger" disabled={remove.isPending} onClick={() => { if (window.confirm(`Delete cargo listing “${m.title}”?`)) remove.mutate(m.id); }} aria-label={`Delete ${m.title}`}>Delete</Button>
              </li>;
            })}</ul> : <p className="muted">No listings match these search and filter settings.</p>;
          })()}
          {remove.isError && <p className="form-error" role="alert">{remove.error instanceof Error ? remove.error.message : "Could not delete the listing."}</p>}
        </div>
      )}
    </div>
  );
}

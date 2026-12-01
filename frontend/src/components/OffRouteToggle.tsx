import { useId } from "react";

interface Props {
  checked: boolean;
  onChange: (value: boolean) => void;
  disabled?: boolean;
}

/** The driver-controlled option. Off by default. It never relaxes capacity, safety, or timing rules. */
export function OffRouteToggle({ checked, onChange, disabled }: Props) {
  const id = useId();
  return (
    <label className="check" htmlFor={id}>
      <input
        id={id}
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span>
        <strong>Allow off-route pickups and drops (up to 40 km combined round trip)</strong>
        <span className="field__hint" style={{ display: "block" }}>
          Off: only stops on your route. On: pickup and drop detours combined may add up to 40 km by road.
          Capacity, cargo and timing rules still apply.
        </span>
      </span>
    </label>
  );
}

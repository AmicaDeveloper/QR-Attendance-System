import { useEffect, useId, useRef, useState } from "react";
import { X } from "lucide-react";
import { useDebounce } from "../hooks/useDebounce";

/**
 * Search-as-you-type picker for long lists (students, lecturers, sessions).
 * load(query) → Promise<[{value, label}]>. `value` is the selected option ({value,label}) or null.
 */
export default function RemoteSelect({ label, hint, value, onChange, load, placeholder = "Type to search…", minChars = 1 }) {
  const id = useId();
  const [text, setText] = useState("");
  const [options, setOptions] = useState([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const debounced = useDebounce(text, 300);
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    if (!open || debounced.trim().length < minChars) { setOptions([]); return undefined; }
    let cancelled = false;
    setLoading(true);
    loadRef.current(debounced.trim()).then((o) => { if (!cancelled) setOptions(o); }).catch(() => { if (!cancelled) setOptions([]); }).finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [debounced, open, minChars]);

  const pick = (o) => { onChange(o); setText(""); setOpen(false); };
  return (
    <div className="field" style={{ position: "relative" }}>
      <label htmlFor={id}>{label}</label>
      {value ? (
        <div className="row" style={{ gap: "0.5rem" }}>
          <span className="badge info" style={{ fontSize: "0.9rem", padding: "0.3rem 0.7rem" }}>{value.label}</span>
          <button type="button" className="btn ghost small" aria-label={`Clear ${label}`} onClick={() => onChange(null)}><X size={16} aria-hidden="true" />Clear</button>
        </div>
      ) : (
        <>
          <input id={id} className="input" role="combobox" aria-expanded={open} aria-controls={`${id}-list`} aria-autocomplete="list" autoComplete="off" placeholder={placeholder}
            value={text} onChange={(e) => { setText(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} onKeyDown={(e) => { if (e.key === "Escape") setOpen(false); }} />
          {open && text.trim().length >= minChars && (
            <ul id={`${id}-list`} role="listbox" aria-label={`${label} results`} className="card" style={{ position: "absolute", top: "100%", left: 0, right: 0, zIndex: 20, margin: 0, padding: "0.25rem", listStyle: "none", maxHeight: 240, overflow: "auto" }}>
              {loading && <li className="muted" style={{ padding: "0.5rem" }}>Searching…</li>}
              {!loading && options.length === 0 && <li className="muted" style={{ padding: "0.5rem" }}>No matches</li>}
              {options.map((o) => (
                <li key={o.value} role="option" aria-selected="false">
                  <button type="button" className="btn ghost" style={{ width: "100%", justifyContent: "flex-start" }} onClick={() => pick(o)}>{o.label}</button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      {hint && <span className="hint">{hint}</span>}
    </div>
  );
}

import { forwardRef, useState } from "react";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

/**
 * PhoneInput — enforces exactly 10 digits.
 *  - Blocks non-digits and any input beyond 10 digits (as user types).
 *  - Shows an inline error and calls onValidChange(bool) whenever validity changes.
 *
 * Props:
 *   value        (string) — 10-digit numeric string
 *   onChange     (v: string) => void
 *   required     (bool)   — default true. If true, empty is invalid.
 *   onValidChange (bool) => void — optional, notified when validity changes
 *   showError    (bool)   — default true. Set false to suppress inline red message.
 *   ...          — any Input prop (placeholder, testid, disabled, className, etc.)
 */
const PhoneInput = forwardRef(function PhoneInput(
  {
    value = "",
    onChange,
    required = true,
    onValidChange,
    showError = true,
    className,
    ...rest
  },
  ref
) {
  const [touched, setTouched] = useState(false);

  const sanitize = (raw) => (raw || "").replace(/\D+/g, "").slice(0, 10);

  const isValid = (v) => {
    if (!v && !required) return true;
    return /^\d{10}$/.test(v);
  };

  const handleChange = (e) => {
    const clean = sanitize(e.target.value);
    onChange?.(clean);
    onValidChange?.(isValid(clean));
  };

  const handleBlur = () => setTouched(true);

  const valid = isValid(value);
  const err = touched && !valid;

  return (
    <>
      <Input
        ref={ref}
        type="tel"
        inputMode="numeric"
        autoComplete="tel"
        maxLength={10}
        pattern="\d{10}"
        placeholder="10-digit mobile number"
        value={value || ""}
        onChange={handleChange}
        onBlur={handleBlur}
        aria-invalid={err ? "true" : "false"}
        className={cn(err && "border-destructive focus-visible:ring-destructive", className)}
        {...rest}
      />
      {err && showError && (
        <p className="text-xs text-destructive mt-1" data-testid={`${rest["data-testid"] || "phone"}-error`}>
          {(!value && required)
            ? "Give correct number — mobile is required (10 digits)"
            : "Give correct number — must be exactly 10 digits"}
        </p>
      )}
    </>
  );
});

export default PhoneInput;

/**
 * Standalone validator — reuse anywhere before submit.
 * Returns { ok: bool, error: string|null }.
 */
export function validatePhone(value, { required = true } = {}) {
  const v = (value || "").replace(/\D+/g, "");
  if (!v) {
    return required
      ? { ok: false, error: "Give correct number — mobile is required (10 digits)" }
      : { ok: true, error: null };
  }
  if (v.length !== 10) {
    return { ok: false, error: "Give correct number — must be exactly 10 digits" };
  }
  return { ok: true, error: null };
}

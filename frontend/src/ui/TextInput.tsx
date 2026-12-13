import { forwardRef, useState, type InputHTMLAttributes } from "react";
import { Field, type FieldOwn } from "./Field";

export type TextInputProps = FieldOwn & InputHTMLAttributes<HTMLInputElement>;

export const TextInput = forwardRef<HTMLInputElement, TextInputProps>(function TextInput(
  { id, label, hint, error, required, help, className, type, ...props }, ref,
) {
  const [revealed, setRevealed] = useState(false);
  const isPassword = type === "password";
  const toggle = isPassword ? (
    <button
      type="button"
      className="btn btn-quiet btn-sm password-toggle"
      aria-controls={id}
      aria-pressed={revealed}
      aria-label={revealed ? "Hide typed value" : "Show typed value"}
      disabled={props.disabled}
      onClick={() => setRevealed(value => !value)}
    >
      {revealed ? "Hide" : "Show"}
    </button>
  ) : undefined;
  return (
    <Field id={id} label={label} hint={hint} error={error} required={required} help={help} suffix={toggle}>
      <input {...props} type={isPassword && revealed ? "text" : type} ref={ref} className={["form-control", className].filter(Boolean).join(" ")} />
    </Field>
  );
});

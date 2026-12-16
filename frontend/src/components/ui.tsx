import { Info, LoaderCircle, RotateCcw } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "teal";

const VARIANTS: Record<Variant, string> = {
  primary:
    "bg-lavender-600 text-white hover:bg-lavender-700 active:bg-lavender-800 disabled:bg-lavender-200 disabled:text-lavender-700",
  teal: "bg-teal-600 text-white hover:bg-teal-700 disabled:bg-teal-100 disabled:text-teal-700",
  secondary:
    "bg-surface text-ink border border-line hover:border-lavender-200 hover:bg-lavender-50 disabled:opacity-60",
  ghost: "text-lavender-700 hover:bg-lavender-50 disabled:opacity-60",
};

export function Button({
  variant = "primary",
  busy = false,
  icon,
  children,
  className = "",
  disabled,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  busy?: boolean;
  icon?: ReactNode;
}) {
  return (
    <button
      type="button"
      className={`inline-flex min-h-12 items-center justify-center gap-2 rounded-full px-5 py-2.5 text-base font-medium transition-colors disabled:cursor-not-allowed ${VARIANTS[variant]} ${className}`}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      {...rest}
    >
      {busy ? <LoaderCircle aria-hidden className="size-5 animate-spin" /> : icon}
      {children}
    </button>
  );
}

/** Gentle notice for problems. Amber, never red: a hiccup is not a mistake. */
export function Notice({
  children,
  onRetry,
  retryLabel = "Try again",
  tone = "amber",
}: {
  children: ReactNode;
  onRetry?: () => void;
  retryLabel?: string;
  tone?: "amber" | "lavender";
}) {
  const colors =
    tone === "amber"
      ? "bg-amber-50 border-amber-100 text-amber-700"
      : "bg-lavender-50 border-lavender-100 text-lavender-800";
  return (
    <div role="status" className={`flex flex-col gap-3 rounded-2xl border p-4 ${colors}`}>
      <div className="flex gap-3">
        <Info aria-hidden className="mt-0.5 size-5 shrink-0" />
        <div className="text-[0.95rem] leading-relaxed">{children}</div>
      </div>
      {onRetry && (
        <Button
          variant="secondary"
          icon={<RotateCcw aria-hidden className="size-4" />}
          onClick={onRetry}
          className="self-start"
        >
          {retryLabel}
        </Button>
      )}
    </div>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-3xl bg-surface p-5 shadow-[0_1px_2px_rgb(43_42_51/0.06)] sm:p-6 ${className}`}>
      {children}
    </section>
  );
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return <p className="text-sm font-medium uppercase tracking-wide text-teal-700">{children}</p>;
}

type ChipTone = "lavender" | "teal" | "leaf" | "amber" | "neutral";

const CHIP_TONES: Record<ChipTone, string> = {
  lavender: "bg-lavender-50 text-lavender-800",
  teal: "bg-teal-50 text-teal-700",
  leaf: "bg-leaf-50 text-leaf-700",
  amber: "bg-amber-50 text-amber-700",
  neutral: "bg-surface-muted text-ink-soft",
};

export function Chip({ children, tone = "neutral", icon }: { children: ReactNode; tone?: ChipTone; icon?: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${CHIP_TONES[tone]}`}
    >
      {icon}
      {children}
    </span>
  );
}

/** A small set of mutually exclusive options, as toggle buttons. */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
  disabled = false,
}: {
  label: string;
  options: readonly { value: T; label: string; lang?: string }[];
  value: T;
  onChange: (value: T) => void;
  disabled?: boolean;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex flex-wrap gap-1 rounded-full bg-surface-muted p-1">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          lang={option.lang}
          aria-pressed={option.value === value}
          disabled={disabled}
          onClick={() => onChange(option.value)}
          className={`min-h-10 rounded-full px-3.5 text-sm font-medium transition-colors disabled:opacity-60 ${
            option.value === value ? "bg-surface text-lavender-800 shadow-sm" : "text-ink-soft hover:text-ink"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

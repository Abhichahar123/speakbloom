import { ArrowLeft, Pencil } from "lucide-react";
import { useId } from "react";

import { Button, Notice } from "./ui";

export const MAX_TRANSCRIPT_CHARS = 2000;

export function TranscriptReview({
  heard,
  value,
  onChange,
  onConfirm,
  onBack,
  confirmLabel,
  backLabel = "Record again",
  pending,
  error,
  onRetry,
  readOnly = false,
}: {
  /** The provider's transcript, kept unchanged for comparison. Null when typed. */
  heard: string | null;
  value: string;
  onChange: (value: string) => void;
  onConfirm: () => void;
  onBack: () => void;
  confirmLabel: string;
  backLabel?: string;
  pending: boolean;
  error: { message: string; retryable: boolean } | null;
  onRetry?: () => void;
  readOnly?: boolean;
}) {
  const fieldId = useId();
  const hintId = useId();
  const trimmed = value.trim();
  const edited = heard !== null && trimmed !== heard.trim();
  const tooLong = value.length > MAX_TRANSCRIPT_CHARS;

  return (
    <div className="flex flex-col gap-4">
      {heard !== null && edited && (
        <div className="rounded-2xl bg-surface-muted p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-ink-soft">What we heard</p>
          <p className="mt-1 text-ink-soft">{heard}</p>
        </div>
      )}

      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <label htmlFor={fieldId} className="font-medium">
            {heard === null ? "Your answer" : "Your words"}
          </label>
          {edited && (
            <span className="inline-flex items-center gap-1 rounded-full bg-lavender-50 px-2.5 py-0.5 text-xs text-lavender-700">
              <Pencil aria-hidden className="size-3" /> Edited by you
            </span>
          )}
        </div>
        <textarea
          id={fieldId}
          aria-describedby={hintId}
          value={value}
          readOnly={readOnly}
          onChange={(event) => onChange(event.target.value)}
          rows={5}
          className="w-full resize-y rounded-2xl border border-line bg-surface p-4 text-lg leading-relaxed text-ink focus:border-lavender-600 focus:outline-none read-only:bg-surface-muted"
        />
        <p id={hintId} className="text-sm text-ink-soft">
          {readOnly
            ? "This is a scripted demo answer, so it can't be edited."
            : heard === null
              ? "Write it the way you would say it: Hindi, English or both are fine."
              : "Fix any words we heard wrong. Keep your own grammar: that's what we'll work on together."}
          {tooLong && ` Please keep it under ${MAX_TRANSCRIPT_CHARS} characters.`}
        </p>
      </div>

      {error && (
        <Notice onRetry={error.retryable && onRetry ? onRetry : undefined}>{error.message}</Notice>
      )}

      <div className="flex flex-wrap gap-2">
        <Button busy={pending} disabled={!trimmed || tooLong} onClick={onConfirm}>
          {confirmLabel}
        </Button>
        <Button
          variant="ghost"
          icon={<ArrowLeft aria-hidden className="size-4" />}
          onClick={onBack}
          disabled={pending}
        >
          {backLabel}
        </Button>
      </div>
    </div>
  );
}

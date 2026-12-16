import type { Span } from "../types/api";

export interface Mark {
  span: Span;
  tone: "focus" | "success" | "evidence";
}

const TONES: Record<Mark["tone"], string> = {
  focus: "bg-lavender-100 text-lavender-800 rounded px-0.5",
  success: "bg-leaf-50 text-leaf-700 rounded px-0.5",
  evidence: "bg-leaf-100 text-leaf-700 rounded px-0.5",
};

/**
 * Text with marked spans. Spans come from the server as code-point offsets
 * (Python string indices), so the text is split by code points, not UTF-16
 * units. Overlapping marks are skipped, keeping the earliest.
 */
export function Highlight({ text, marks, lang }: { text: string; marks: Mark[]; lang?: string }) {
  const chars = Array.from(text);
  const sorted = [...marks]
    .filter((mark) => mark.span.start < mark.span.end && mark.span.end <= chars.length)
    .sort((a, b) => a.span.start - b.span.start);

  const parts: { text: string; tone?: Mark["tone"] }[] = [];
  let cursor = 0;
  for (const mark of sorted) {
    if (mark.span.start < cursor) continue;
    if (mark.span.start > cursor) parts.push({ text: chars.slice(cursor, mark.span.start).join("") });
    parts.push({ text: chars.slice(mark.span.start, mark.span.end).join(""), tone: mark.tone });
    cursor = mark.span.end;
  }
  if (cursor < chars.length) parts.push({ text: chars.slice(cursor).join("") });

  return (
    <p lang={lang} className="text-lg leading-relaxed">
      {parts.map((part, index) =>
        part.tone ? (
          <mark key={index} className={TONES[part.tone]} data-tone={part.tone}>
            {part.text}
          </mark>
        ) : (
          <span key={index}>{part.text}</span>
        ),
      )}
    </p>
  );
}

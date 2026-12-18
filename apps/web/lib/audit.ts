// Display helpers for the reviewer's audit log. The log itself is never changed: this only groups what is shown.

type Entry = { ts: string; actor: string; event: string; details: unknown };

export type AuditGroup<T extends Entry> = { entry: T; count: number; oldest: string };

// Same JSON for the same details, whatever order the keys came in.
function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object") {
    const o = value as Record<string, unknown>;
    return `{${Object.keys(o).sort().map((k) => `${JSON.stringify(k)}:${canonical(o[k])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

/** Collapses back-to-back entries that differ only in time (e.g. a reviewer reopening the page), newest first. */
export function groupRepeats<T extends Entry>(entries: T[]): AuditGroup<T>[] {
  const groups: (AuditGroup<T> & { key: string })[] = [];
  for (const e of entries) {
    const key = `${e.actor}|${e.event}|${canonical(e.details)}`;
    const last = groups[groups.length - 1];
    if (last && last.key === key) {
      last.count += 1;
      last.oldest = e.ts;
    } else {
      groups.push({ key, entry: e, count: 1, oldest: e.ts });
    }
  }
  return groups.map(({ entry, count, oldest }) => ({ entry, count, oldest }));
}

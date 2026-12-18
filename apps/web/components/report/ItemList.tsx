import { ITEM_STATUS } from "@/components/status";
import { FilmIcon } from "@/components/Icons";
import { Badge, Card, CardTitle } from "@/components/ui";
import type { Report } from "@/lib/types";

/** Every expected item with what the footage shows; a tap on a photo opens it full screen. */
export function ItemList({ report, media, onOpen }: {
  report: Report;
  media: Record<string, string>;
  onOpen: (url: string, alt: string) => void;
}) {
  return (
    <Card>
      <CardTitle icon={<FilmIcon className="h-6 w-6" />}>What the recording shows</CardTitle>
      <ul className="mt-2 divide-y divide-line">
        {report.items.map((i) => {
          const thumb = i.annotated ? media[`frame:${i.annotated}`] : undefined;
          const alt = `${i.name} in the recording`;
          return (
            <li key={i.item_id} className="flex gap-3 py-3">
              {thumb ? (
                <button
                  className="h-[106px] w-20 flex-none overflow-hidden rounded-lg ring-1 ring-line"
                  onClick={() => onOpen(thumb, alt)}
                  aria-label={`Open the photo of the ${i.name}`}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element -- short-lived signed URL, not optimisable */}
                  <img src={thumb} alt={alt} className="h-full w-full object-cover" />
                </button>
              ) : (
                <span className="flex h-[106px] w-20 flex-none items-center justify-center rounded-lg border border-dashed border-line px-1 text-center text-xs text-muted">
                  No photo
                </span>
              )}
              <div className="min-w-0 flex-1">
                <div className="flex items-start justify-between gap-2">
                  <span className="font-medium">
                    {i.name}
                    {i.expected_qty > 1 && <span className="text-muted"> × {i.expected_qty}</span>}
                  </span>
                  <Badge tone={ITEM_STATUS[i.status].tone}>{ITEM_STATUS[i.status].label}</Badge>
                </div>
                <p className="mt-1 text-sm text-muted">{i.explanation}</p>
              </div>
            </li>
          );
        })}
      </ul>
      {report.items.some((i) => i.annotated) && (
        <p className="mt-1 text-xs text-muted">Tap a photo to see it full size.</p>
      )}
    </Card>
  );
}

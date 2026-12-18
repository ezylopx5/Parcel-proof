"use client";

import { useEffect } from "react";

export type Photo = { url: string; alt: string };

/** Full-screen view of one evidence photo. Closes on Escape, the Close button or a tap outside the photo. */
export function PhotoViewer({ photo, onClose }: { photo: Photo | null; onClose: () => void }) {
  useEffect(() => {
    if (!photo) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = overflow;
      window.removeEventListener("keydown", onKey);
    };
  }, [photo, onClose]);

  if (!photo) return null;
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={photo.alt}
      className="fixed inset-0 z-50 flex flex-col bg-black/95"
      onClick={onClose}
    >
      <div className="flex justify-end px-3 pt-[max(env(safe-area-inset-top),12px)]">
        <button
          autoFocus
          className="min-h-11 rounded-full bg-white/15 px-5 text-sm font-semibold text-white"
          onClick={(e) => {
            e.stopPropagation();
            onClose();
          }}
        >
          Close
        </button>
      </div>
      <div className="flex min-h-0 flex-1 items-center justify-center p-3">
        {/* eslint-disable-next-line @next/next/no-img-element -- short-lived signed URL, not optimisable */}
        <img
          src={photo.url}
          alt={photo.alt}
          className="max-h-full max-w-full rounded-lg object-contain"
          onClick={(e) => e.stopPropagation()}
        />
      </div>
      <p className="px-4 pb-[max(env(safe-area-inset-bottom),16px)] pt-2 text-center text-sm text-white/80">
        {photo.alt}
      </p>
    </div>
  );
}

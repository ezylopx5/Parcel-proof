"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ClaimForm } from "@/components/ClaimForm";
import { HoldStillRing } from "@/components/HoldStillRing";
import { StepIcon } from "@/components/StepIcon";
import { StepStrip } from "@/components/StepStrip";
import { CameraIcon, ListIcon, OpenBoxArt, Snowflake } from "@/components/Icons";
import { Button, ButtonLink, Card, CardTitle, Notice, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  CaptureController,
  INITIAL_SNAPSHOT,
  checkEnvironment,
  type CaptureSnapshot,
} from "@/lib/capture/controller";
import { pickMimeType } from "@/lib/capture/recorder";
import type { Claim, FinalizeResponse, OrderDetail } from "@/lib/types";

const CAMERA_PHASES = new Set(["starting", "recording", "interrupted", "resuming", "stopping"]);

export function CaptureScreen() {
  const { orderId } = useParams<{ orderId: string }>();
  const router = useRouter();
  const auth = useAuth("customer");
  const videoRef = useRef<HTMLVideoElement>(null);
  const ctrlRef = useRef<CaptureController | null>(null);
  const [snap, setSnap] = useState<CaptureSnapshot>(INITIAL_SNAPSHOT);
  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [blocker, setBlocker] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Load the order and check that this browser can record.
  useEffect(() => {
    if (!auth) return;
    api<OrderDetail>(`/orders/${encodeURIComponent(orderId)}`).then(
      (o) => {
        setOrder(o);
        setBlocker(checkEnvironment() ?? (pickMimeType() ? null : "This browser can't record video. Use Chrome on Android."));
      },
      (e) => setBlocker(errorText(e)),
    );
  }, [auth, orderId]);

  // One controller per mounted screen. Cleanup stops the camera (also when the route is hidden).
  const ready = !!order && !blocker;
  useEffect(() => {
    const video = videoRef.current;
    const mime = pickMimeType();
    if (!ready || !video || !mime) return;
    const ctrl = new CaptureController(video, mime, setSnap);
    ctrlRef.current = ctrl;
    queueMicrotask(() => setSnap(ctrl.snapshot()));
    return () => {
      ctrl.dispose();
      ctrlRef.current = null;
    };
  }, [ready]);

  // Live hints while recording.
  const interval = snap.session?.capture.hint_interval_ms ?? 500;
  useEffect(() => {
    if (snap.phase !== "recording") return;
    const id = window.setInterval(() => ctrlRef.current?.tick(), interval);
    return () => window.clearInterval(id);
  }, [snap.phase, interval]);

  // Backgrounding the tab interrupts the recording; the server records the gap.
  useEffect(() => {
    const onVisibility = () => {
      if (document.visibilityState === "hidden") void ctrlRef.current?.interrupt();
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  // Warn before closing the tab with an unsubmitted recording.
  const unsaved = snap.phase !== "idle" && snap.phase !== "starting" && !submitting;
  useEffect(() => {
    if (!unsaved) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [unsaved]);

  async function run(action: (c: CaptureController) => Promise<void>) {
    const ctrl = ctrlRef.current;
    if (!ctrl) return;
    setError(null);
    try {
      await action(ctrl);
    } catch (e) {
      setError(errorText(e));
    }
  }

  async function submitClaim(claim: Claim) {
    const ctrl = ctrlRef.current;
    const sessionId = snap.session?.session_id;
    if (!ctrl || !sessionId) return;
    setSubmitting(true);
    setError(null);
    const stats = await ctrl.uploadsDone();
    if (stats?.fatal) {
      setError(stats.fatal);
      setSubmitting(false);
      return;
    }
    try {
      const res = await api<FinalizeResponse>(`/sessions/${sessionId}/finalize`, { method: "POST", json: { claim } });
      router.replace(`/cases/${res.case_id}`);
    } catch (e) {
      setError(errorText(e));
      setSubmitting(false);
    }
  }

  if (blocker) {
    return (
      <main className="mx-auto w-full max-w-md space-y-4 px-4 py-10">
        <h1 className="text-2xl font-bold">Can&apos;t record here</h1>
        <Notice tone="warn">{blocker}</Notice>
        <ButtonLink href={`/orders/${orderId}`} variant="secondary">
          Back to the order
        </ButtonLink>
      </main>
    );
  }

  const cameraVisible = CAMERA_PHASES.has(snap.phase);
  return (
    <>
      {/* Always mounted so the controller has a video element; shown only while the camera is on. */}
      <div className={cameraVisible ? "fixed inset-0 z-10 bg-black" : "hidden"}>
        <video ref={videoRef} className="h-full w-full object-cover" playsInline muted autoPlay />
        {cameraVisible && (
          <RecordingOverlay snap={snap} error={error} onAction={run} />
        )}
      </div>
      {!cameraVisible &&
        (!auth || !order ? (
          <Spinner />
        ) : snap.phase === "stopped" ? (
          <main className="mx-auto w-full max-w-md px-4 py-6 winter:pt-10">
            <ClaimForm
              order={order}
              snap={snap}
              submitting={submitting}
              error={error}
              onSubmit={submitClaim}
            />
          </main>
        ) : (
          <StartNotice order={order} error={error} onStart={() => run((c) => c.start(order.order_id))} />
        ))}
    </>
  );
}

function StartNotice({ order, error, onStart }: { order: OrderDetail; error: string | null; onStart: () => void }) {
  return (
    <main className="mx-auto w-full max-w-md space-y-4 px-4 py-6 winter:pt-10">
      <p className="text-sm text-muted">{order.title}</p>
      <h1 className="text-2xl font-bold tracking-tight">Before you start</h1>
      <p className="text-[15px] text-muted">One take, six guided steps. The screen tells you what to show next.</p>
      <StepStrip />
      <Card surface="bg-brand-soft ring-1 ring-brand-line winter:bg-card winter:ring-line">
        <OpenBoxArt className="absolute bottom-2 right-2 h-16 w-20 winter:hidden" />
        <Snowflake className="absolute right-3 top-3 hidden h-7 w-7 text-sky-100/80 winter:block" />
        <CardTitle icon={<ListIcon className="h-6 w-6" />} className="mb-2">Have ready</CardTitle>
        <ul className="list-disc space-y-1 pl-5 pr-20 text-[15px] marker:text-brand winter:pr-0">
          <li>The sealed parcel, label facing up</li>
          <li>A clear table with good light</li>
          <li>Scissors or a cutter</li>
        </ul>
      </Card>
      <dl className="pp-card grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 rounded-2xl bg-sunken p-4 text-sm ring-1 ring-line">
        <dt className="font-semibold">Recorded</dt>
        <dd>Rear-camera video (no sound) and a few photos</dd>
        <dt className="font-semibold">Who sees it</dt>
        <dd>You, and the seller if you send them the report</dd>
        <dt className="font-semibold">Kept</dt>
        <dd>30 days, on the ParcelProof machine only</dd>
      </dl>
      <p className="text-sm text-muted">Recording is optional. Keep this screen open until you finish.</p>
      {error && <Notice>{error}</Notice>}
      <Button className="w-full" onClick={onStart}>
        <CameraIcon className="h-6 w-6" />
        Start recording
      </Button>
      <ButtonLink href={`/orders/${order.order_id}`} variant="ghost" className="w-full">
        Not now
      </ButtonLink>
    </main>
  );
}

function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function RecordingOverlay({ snap, error, onAction }: {
  snap: CaptureSnapshot;
  error: string | null;
  onAction: (a: (c: CaptureController) => Promise<void>) => void;
}) {
  const { session, specs, phase, uploads } = snap;
  if (!session || !specs) {
    return (
      <div className="absolute inset-x-0 bottom-0 p-6 text-white">
        <p className="text-lg">Starting the camera…</p>
        {error && <p className="mt-2 text-rose-300">{error}</p>}
      </div>
    );
  }
  const step = session.steps[snap.stepIndex];
  const spec = specs[step];
  const cfg = session.capture;
  const elapsed = snap.now - snap.recordingStartedAt;
  const inStep = (snap.now - snap.stepStartedAt) / 1000;
  const waitFor = Math.ceil(spec.minSeconds - inStep);
  const last = snap.stepIndex === session.steps.length - 1;
  const stills = snap.stills[step] ?? 0;
  const waiting = uploads ? uploads.pending : 0;
  const nextStep = last ? null : session.steps[snap.stepIndex + 1];
  const needsPhoto = spec.stills > 0;

  return (
    <>
      {/* top bar */}
      <div className="absolute inset-x-0 top-0 bg-gradient-to-b from-black/70 to-transparent px-4 pt-[max(env(safe-area-inset-top),12px)] pb-6 text-white">
        <div className="flex items-center justify-between text-sm font-semibold">
          <span className="flex items-center gap-2">
            <span className={`h-2.5 w-2.5 rounded-full ${phase === "recording" ? "animate-pulse bg-rose-500" : "bg-slate-400"}`} />
            {phase === "recording" ? "REC" : "PAUSED"} {clock(elapsed)}
          </span>
          <span>
            Step {snap.stepIndex + 1} of {session.steps.length}
          </span>
          <span className={uploads?.lastError ? "text-amber-300" : "text-white/80"}>
            {uploads?.lastError ? "Retrying upload" : waiting > 0 ? `Uploading · ${waiting}` : "Uploaded ✓"}
          </span>
        </div>
        <div className="mt-3 flex gap-1">
          {session.steps.map((s, i) => (
            <span
              key={s}
              className={`h-1 flex-1 rounded-full ${
                i < snap.stepIndex ? (snap.skipped.includes(s) ? "bg-amber-400" : "bg-teal-400") : i === snap.stepIndex ? "bg-white" : "bg-white/30"
              }`}
            />
          ))}
        </div>
      </div>

      {(phase === "interrupted" || phase === "resuming") && (
        <div className="absolute inset-0 flex items-center justify-center bg-black/70 p-6">
          <div className="w-full max-w-sm space-y-4 rounded-2xl bg-popover p-5 text-ink">
            <p className="text-lg font-bold">Recording was interrupted</p>
            <p className="text-[15px]">You can continue; the gap will be noted in your report.</p>
            {error && <Notice>{error}</Notice>}
            <Button className="w-full" disabled={phase === "resuming"} onClick={() => onAction((c) => c.resume())}>
              {phase === "resuming" ? "Restarting camera…" : "Continue recording"}
            </Button>
            <Button variant="secondary" className="w-full" onClick={() => onAction((c) => c.finish(false))}>
              Finish now
            </Button>
          </div>
        </div>
      )}

      {phase === "stopping" && (
        <div className="absolute inset-0 flex items-center justify-center bg-black/70 text-lg text-white">
          Saving the last part…
        </div>
      )}

      {phase === "recording" && needsPhoto && (
        <HoldStillRing
          key={step}
          progress={snap.hints.steadyMs / (cfg.still_hold_s * 1000)}
          done={stills >= spec.stills}
        />
      )}

      {/* bottom sheet */}
      {phase === "recording" && (
        <div className="absolute inset-x-0 bottom-0 rounded-t-3xl bg-black/75 px-5 pt-5 pb-[max(env(safe-area-inset-bottom),20px)] text-white backdrop-blur">
          <p className="flex items-center gap-2 text-sm font-semibold uppercase tracking-widest text-teal-300">
            <StepIcon step={step} className="h-5 w-5" />
            {spec.title}
          </p>
          <p className="mt-1.5 text-2xl font-semibold leading-snug">{spec.prompt}</p>
          {nextStep && specs[nextStep] && (
            <p className="mt-1 text-sm text-white/60">Next: {specs[nextStep].title}</p>
          )}
          <div className="mt-3 flex min-h-8 flex-wrap gap-2">
            <Hints snap={snap} />
            {elapsed / 1000 >= cfg.soft_warning_s && (
              <Chip tone="warn">Please finish soon. Recording stops at {clock(cfg.hard_stop_s * 1000)}.</Chip>
            )}
            {spec.stills > 0 && stills >= spec.stills && (
              <Chip tone="good">✓ {spec.stills === 1 ? "Photo taken" : `${stills} photos taken`}</Chip>
            )}
          </div>
          <div className="mt-4 flex items-center gap-3">
            <button
              className="min-h-12 flex-none rounded-xl px-3 text-left text-sm text-white/70"
              onClick={() => onAction(async (c) => c.skip())}
            >
              Skip
              <span className="block text-[11px] leading-tight text-white/50">weakens your evidence</span>
            </button>
            <Button
              className="flex-1"
              disabled={waitFor > 0}
              onClick={() => onAction(async (c) => c.next())}
            >
              {waitFor > 0 ? `Keep going · ${waitFor}s` : last ? "Finish recording" : "Next step →"}
            </Button>
          </div>
        </div>
      )}
    </>
  );
}

function Chip({ tone, children }: { tone: "good" | "warn" | "neutral"; children: React.ReactNode }) {
  const cls = {
    good: "bg-teal-500/25 text-teal-100",
    warn: "bg-amber-400/25 text-amber-100",
    neutral: "bg-white/15 text-white/90",
  }[tone];
  return <span className={`rounded-full px-3 py-1 text-sm ${cls}`}>{children}</span>;
}

function Hints({ snap }: { snap: CaptureSnapshot }) {
  const step = snap.session?.steps[snap.stepIndex];
  const spec = step ? snap.specs?.[step] : null;
  const cfg = snap.session?.capture;
  if (!spec || !cfg || !step) return null;
  const h = snap.hints;
  const out: React.ReactNode[] = [];
  if (spec.hints.includes("qr") && snap.qrSupported)
    out.push(
      <Chip key="qr" tone={h.qr ? "good" : "neutral"}>
        {h.qr ? "✓ QR seal found" : "Looking for the QR seal…"}
      </Chip>,
    );
  if (spec.hints.includes("dark") && h.dark) out.push(<Chip key="dark" tone="warn">Too dark. Add light.</Chip>);
  if (spec.hints.includes("blur") && h.blurry) out.push(<Chip key="blur" tone="warn">Too blurry. Hold steady.</Chip>);
  if (spec.hints.includes("motion") && h.fast) out.push(<Chip key="fast" tone="warn">Moving too fast. Turn slowly.</Chip>);
  return <>{out}</>;
}

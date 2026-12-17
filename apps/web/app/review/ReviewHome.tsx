"use client";

import { AppShell } from "@/components/AppShell";
import { Card, Spinner } from "@/components/ui";
import { useAuth } from "@/lib/auth";

// The queue, case page and decisions arrive in M4.
export function ReviewHome() {
  const auth = useAuth("reviewer");
  if (!auth) return <Spinner />;
  return (
    <AppShell auth={auth} title="Review queue">
      <Card>
        <p className="text-[15px] text-muted">No cases to review yet.</p>
      </Card>
    </AppShell>
  );
}

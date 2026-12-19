// The Verify page's row for the locked copy of the signed manifest in Amazon S3 (backend core/cloud_archive.py).
import type { Check } from "./verify.ts";

export type Archive = {
  store: string;
  status: "match" | "mismatch" | "unreachable";
  region: string;
  archived_at: string;
  lock_mode?: string | null;
  retain_until?: string | null;
};

const REGIONS: Record<string, string> = { "ap-south-1": "Mumbai", "ap-south-2": "Hyderabad", "us-east-1": "N. Virginia" };

function day(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}

export function archiveCheck(a: Archive | null | undefined): Check | null {
  if (!a) return null;
  const where = REGIONS[a.region] ? `${REGIONS[a.region]} (${a.region})` : a.region;
  if (a.status === "match") {
    const lock = a.lock_mode === "COMPLIANCE" ? "Compliance lock" : "Lock";
    return {
      id: "s3",
      state: "pass",
      label: "Matches the copy locked in Amazon S3",
      detail: `S3 Object Lock, ${where}. ${lock} until ${day(a.retain_until)}: no one can change or delete it, not even the account owner.`,
    };
  }
  if (a.status === "mismatch") {
    return {
      id: "s3",
      state: "fail",
      label: "Doesn't match the copy locked in Amazon S3",
      detail: `The signed manifest here differs from the one locked in ${where} on ${day(a.archived_at)}. It was changed or re-signed after that.`,
    };
  }
  return {
    id: "s3",
    state: "warn",
    label: "Couldn't reach Amazon S3 to compare the locked copy",
    detail: `A copy was locked in ${where} on ${day(a.archived_at)}. Try again later.`,
  };
}

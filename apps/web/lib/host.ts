/**
 * True when the page was opened from this machine or the home network (localhost, 10.x, 172.16–31.x,
 * 192.168.x). The public HTTPS link is not local, so it never shows the one-tap demo accounts; the server
 * refuses the demo password there anyway (backend/parcelproof/api/public_link.py).
 */
export function isLocalHost(hostname: string): boolean {
  const h = hostname.toLowerCase().replace(/^\[|\]$/g, "");
  if (h === "localhost" || h === "::1") return true;
  const m = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(h);
  if (!m) return false;
  const [a, b] = [Number(m[1]), Number(m[2])];
  return a === 127 || a === 10 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168);
}

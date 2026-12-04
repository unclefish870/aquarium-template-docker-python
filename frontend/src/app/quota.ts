/** The cgroup CPU quota as people read it: `cpu.max` ("150000 100000") in cores (1.5). */

/** The quota in cores, rounded to two places; `null` without a quota ("max 100000", none, unreadable). */
export function quotaCores(quota: string | null | undefined): number | null {
  const parts = (quota ?? "").trim().split(/\s+/);
  if (parts.length !== 2 || parts[0] === "max") {
    return null;
  }
  const limit = Number(parts[0]);
  const period = Number(parts[1]);
  if (!Number.isFinite(limit) || !Number.isFinite(period) || period <= 0) {
    return null;
  }
  return Math.round((limit / period) * 100) / 100;
}

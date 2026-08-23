import { beforeEach, describe, expect, it, vi } from "vitest";

const { query } = vi.hoisted(() => ({ query: vi.fn() }));
vi.mock("@/lib/db", () => ({ db: { query } }));

import { getAnalyticsSnapshot } from "./analytics-dashboard";

describe("analytics dashboard snapshot", () => {
  beforeEach(() => {
    query.mockReset();
  });

  it("reports all human visits and keeps automated requests separate", async () => {
    const bucket = new Date("2026-08-23T00:00:00.000Z");
    query
      .mockResolvedValueOnce({
        rows: [{
          visits: "12",
          unique_consenting_visitors: "4",
          automated_requests: "3",
        }],
      })
      .mockResolvedValueOnce({ rows: [{ path: "/", visits: "9" }] })
      .mockResolvedValueOnce({ rows: [{ bucket, visits: "12" }] });

    const snapshot = await getAnalyticsSnapshot({
      key: "24h",
      label: "Last 24 hours",
      from: new Date("2026-08-22T12:00:00.000Z"),
      to: new Date("2026-08-23T12:00:00.000Z"),
      bucket: "hour",
    });

    expect(snapshot).toEqual({
      summary: {
        visits: 12,
        uniqueConsentingVisitors: 4,
        automatedRequests: 3,
      },
      topPages: [{ path: "/", visits: 9 }],
      trend: [{ bucket, visits: 12 }],
    });
    expect(query).toHaveBeenCalledTimes(3);
    expect(query.mock.calls[0]?.[0]).toContain("FILTER (WHERE NOT is_automated)");
    expect(query.mock.calls[1]?.[0]).toContain("AND NOT is_automated");
    expect(query.mock.calls[2]?.[0]).toContain("AND NOT is_automated");
  });
});

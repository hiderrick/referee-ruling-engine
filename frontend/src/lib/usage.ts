import { createHmac, randomBytes } from "node:crypto";
import type { PoolClient } from "pg";
import type { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";
import { db } from "@/lib/db";
import {
  quotaConfig,
  usageForCount,
  type PlanTier,
  type UsageStatus,
} from "@/lib/quota-policy";

export type { PlanTier, UsageStatus } from "@/lib/quota-policy";

export interface RequestActor {
  actorKey: string;
  userId: string | null;
  anonymousVisitorId: string | null;
  anonymousCookie: string | null;
  ipHash: string | null;
  tier: PlanTier;
}

export interface PromptReservation {
  attemptId: string;
  usage: UsageStatus;
}

export class QuotaExceededError extends Error {
  constructor(public readonly usage: UsageStatus) {
    super("Prompt limit reached.");
  }
}

const ANONYMOUS_COOKIE = "asktheref_visitor";
const ANONYMOUS_COOKIE_MAX_AGE = 60 * 60 * 24 * 365;
const RESERVATION_SECONDS = 120;
const ANONYMOUS_IP_HOURLY_LIMIT = 10;

function identitySecret(): string {
  const secret =
    process.env.ANONYMOUS_ID_SECRET ?? process.env.BETTER_AUTH_SECRET;
  if (!secret) {
    throw new Error("ANONYMOUS_ID_SECRET or BETTER_AUTH_SECRET is required.");
  }
  return secret;
}

function digest(value: string): string {
  return createHmac("sha256", identitySecret()).update(value).digest("hex");
}

function requestIp(request: NextRequest): string | null {
  const forwarded = request.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  return forwarded || request.headers.get("x-real-ip") || null;
}

export function setAnonymousCookie(
  response: NextResponse,
  rawToken: string | null,
): void {
  if (!rawToken) return;
  response.cookies.set(ANONYMOUS_COOKIE, rawToken, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    maxAge: ANONYMOUS_COOKIE_MAX_AGE,
    path: "/",
    priority: "high",
  });
}

async function paidTierForUser(userId: string): Promise<PlanTier> {
  const result = await db.query<{ tier: PlanTier }>(
    `SELECT tier
       FROM billing_subscriptions
      WHERE user_id = $1
        AND status IN ('active', 'trialing')
      LIMIT 1`,
    [userId],
  );
  return result.rows[0]?.tier ?? "free";
}

export async function resolveRequestActor(
  request: NextRequest,
): Promise<RequestActor> {
  const session = await auth.api.getSession({ headers: request.headers });
  if (session?.user.id) {
    const tier = await paidTierForUser(session.user.id);
    return {
      actorKey: `user:${session.user.id}`,
      userId: session.user.id,
      anonymousVisitorId: null,
      anonymousCookie: null,
      ipHash: null,
      tier,
    };
  }

  const existingToken = request.cookies.get(ANONYMOUS_COOKIE)?.value;
  const rawToken = existingToken ?? randomBytes(32).toString("base64url");
  const tokenHash = digest(rawToken);
  const ip = requestIp(request);
  const ipHash = ip ? digest(`ip:${ip}`) : null;
  const result = await db.query<{ id: string }>(
    `INSERT INTO anonymous_visitors (token_hash, ip_hash)
         VALUES ($1, $2)
     ON CONFLICT (token_hash) DO UPDATE
         SET last_seen_at = now(), ip_hash = COALESCE(EXCLUDED.ip_hash, anonymous_visitors.ip_hash)
     RETURNING id`,
    [tokenHash, ipHash],
  );
  const visitorId = result.rows[0].id;
  return {
    actorKey: `anon:${visitorId}`,
    userId: null,
    anonymousVisitorId: visitorId,
    anonymousCookie: existingToken ? null : rawToken,
    ipHash,
    tier: "free",
  };
}

async function activeUsage(
  client: PoolClient,
  actorKey: string,
  windowStart: Date,
): Promise<{ count: number; oldest: Date | null }> {
  const result = await client.query<{ count: string; oldest: Date | null }>(
    `SELECT count(*)::text AS count, min(created_at) AS oldest
       FROM prompt_attempts
      WHERE actor_key = $1
        AND created_at >= $2
        AND (
          status = 'completed'
          OR (status = 'reserved' AND reservation_expires_at > now())
        )`,
    [actorKey, windowStart],
  );
  return {
    count: Number(result.rows[0].count),
    oldest: result.rows[0].oldest,
  };
}

export async function getUsageStatus(actor: RequestActor): Promise<UsageStatus> {
  const now = new Date();
  const config = quotaConfig(actor.tier, now);
  const client = await db.connect();
  try {
    const usage = await activeUsage(
      client,
      actor.actorKey,
      config.windowStart,
    );
    return usageForCount(actor.tier, usage.count, usage.oldest, now);
  } finally {
    client.release();
  }
}

export async function reservePrompt(
  actor: RequestActor,
): Promise<PromptReservation> {
  const client = await db.connect();
  try {
    await client.query("BEGIN");
    await client.query("SELECT pg_advisory_xact_lock(hashtext($1))", [
      actor.actorKey,
    ]);
    await client.query(
      `UPDATE prompt_attempts
          SET status = 'failed'
        WHERE actor_key = $1
          AND status = 'reserved'
          AND reservation_expires_at <= now()`,
      [actor.actorKey],
    );

    const now = new Date();
    const config = quotaConfig(actor.tier, now);
    const usage = await activeUsage(
      client,
      actor.actorKey,
      config.windowStart,
    );

    if (actor.anonymousVisitorId && actor.ipHash) {
      const ipResult = await client.query<{ count: string }>(
        `SELECT count(*)::text AS count
           FROM prompt_attempts pa
           JOIN anonymous_visitors av ON av.id = pa.anonymous_visitor_id
          WHERE av.ip_hash = $1
            AND pa.created_at >= now() - interval '1 hour'
            AND (
              pa.status = 'completed'
              OR (pa.status = 'reserved' AND pa.reservation_expires_at > now())
            )`,
        [actor.ipHash],
      );
      if (Number(ipResult.rows[0].count) >= ANONYMOUS_IP_HOURLY_LIMIT) {
        const denied = usageForCount("free", 1, now, now);
        await client.query("ROLLBACK");
        throw new QuotaExceededError(denied);
      }
    }

    if (usage.count >= config.limit) {
      const denied = usageForCount(actor.tier, usage.count, usage.oldest, now);
      await client.query("ROLLBACK");
      throw new QuotaExceededError(denied);
    }

    const inserted = await client.query<{ id: string }>(
      `INSERT INTO prompt_attempts (
          actor_key, user_id, anonymous_visitor_id, tier, status,
          reservation_expires_at
       ) VALUES ($1, $2, $3, $4, 'reserved', now() + ($5 * interval '1 second'))
       RETURNING id`,
      [
        actor.actorKey,
        actor.userId,
        actor.anonymousVisitorId,
        actor.tier,
        RESERVATION_SECONDS,
      ],
    );
    await client.query("COMMIT");
    return {
      attemptId: inserted.rows[0].id,
      usage: usageForCount(actor.tier, usage.count + 1, usage.oldest ?? now, now),
    };
  } catch (error) {
    if (!(error instanceof QuotaExceededError)) {
      await client.query("ROLLBACK").catch(() => undefined);
    }
    throw error;
  } finally {
    client.release();
  }
}

export async function completePrompt(attemptId: string): Promise<void> {
  await db.query(
    `UPDATE prompt_attempts
        SET status = 'completed', completed_at = now()
      WHERE id = $1 AND status = 'reserved'`,
    [attemptId],
  );
}

export async function failPrompt(attemptId: string): Promise<void> {
  await db.query(
    `UPDATE prompt_attempts SET status = 'failed'
      WHERE id = $1 AND status = 'reserved'`,
    [attemptId],
  );
}

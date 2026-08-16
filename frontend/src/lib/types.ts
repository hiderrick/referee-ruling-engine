// Shared types mirroring the backend response schema in MVP.md.
// Frontend-only for now — these describe what /api/v1/rulings will return.

export type RulingVerdict =
  | "Legal"
  | "Illegal"
  | "Insufficient information";

export interface Citation {
  title: string;
  source_url: string;
}

export interface Ruling {
  ruling: RulingVerdict;
  call: string | null;
  explanation: string;
  review_reason: string | null;
  rule_number: string | null;
  section: string | null;
  penalty: string | null;
  assumptions: string[];
  missing_information: string[];
  confidence: number;
  citations: Citation[];
}

export type PlanTier = "free" | "basic" | "premium";

export interface UsageStatus {
  tier: PlanTier;
  limit: number | null;
  remaining: number | null;
  resetAt: string | null;
  period: "rolling_hour" | "utc_day" | "unlimited";
}

export interface AccountStatus {
  authenticated: boolean;
  usage: UsageStatus;
  billing: {
    tier: PlanTier;
    subscriptionStatus: string | null;
    currentPeriodEnd: string | null;
    cancelAtPeriodEnd: boolean;
    hasBillingAccount: boolean;
  };
}

export type RulingResult = Ruling & { usage: UsageStatus };

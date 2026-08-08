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

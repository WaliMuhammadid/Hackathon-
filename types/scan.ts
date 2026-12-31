/**
 * Mirrors backend/app/schemas.py. Keep the field names identical so the
 * response from POST /scan type-checks without a mapping layer.
 */

export type ReadinessStatus = "RED" | "YELLOW" | "GREEN";
export type FindingCategory = "SECURITY" | "LOGIC" | "EDGE_CASE";
export type Severity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
export type EdgeCaseGroup =
  | "EMPTY"
  | "NULL_ZERO"
  | "NETWORK_DROP"
  | "DOUBLE_CLICK"
  | "AUTH_INPUT";

export interface Finding {
  id: string;
  category: FindingCategory;
  severity: Severity;
  file: string;
  line: number;
  title: string;
  plain_english_impact: string;
  original_code: string;
  fixed_code: string;
  unified_diff: string;
}

export interface EdgeCase {
  id: string;
  group: EdgeCaseGroup;
  scenario: string;
  expected_behavior: string;
}

export interface SummaryCounts {
  security: number;
  logic: number;
  edge_cases: number;
  critical: number;
}

export interface ScanRequest {
  code: string;
  language: "ts" | "js" | "py";
  filename?: string;
  pr_url?: string | null;
}

export interface ScanResponse {
  scan_id: string;
  status: ReadinessStatus;
  summary_counts: SummaryCounts;
  findings: Finding[];
  edge_cases: EdgeCase[];
}

// Friendly names for the generated API types. Regenerate with scripts/gen_api_types.sh; never edit by hand.
import type { components } from "./api-types.gen";

type S = components["schemas"];

export type UserOut = S["UserOut"];
export type LoginResponse = S["LoginResponse"];
export type Role = UserOut["role"];
export type OrderSummary = S["OrderSummary"];
export type OrderDetail = S["OrderDetail"];
export type CatalogItem = S["CatalogItem"];
export type StartSessionRequest = S["StartSessionRequest"];
export type StartSessionResponse = S["StartSessionResponse"];
export type CaptureConfig = S["CaptureConfig"];
export type Step = StartSessionResponse["steps"][number];
export type ChunkReceipt = S["ChunkReceipt"];
export type SessionEventRequest = S["SessionEventRequest"];
export type Claim = S["Claim"];
export type ClaimItem = S["ClaimItem"];
export type ClaimType = ClaimItem["type"];
export type FinalizeResponse = S["FinalizeResponse"];
export type CaseOut = S["CaseOut"];
export type CaseStatus = CaseOut["status"];
export type Report = S["Report"];
export type ItemResult = S["ItemResult"];
export type ItemStatus = ItemResult["status"];
export type ClaimOutcomeOut = S["ClaimOutcomeOut"];
export type ClaimOutcome = ClaimOutcomeOut["outcome"];
export type VerifyResponse = S["VerifyResponse"];
export type MainProduct = S["MainProductOut"];
export type EvidenceCheck = S["EvidenceCheck"];
export type CaseDecision = S["CaseDecision"];
export type DecisionAction = CaseDecision["action"];
export type DecisionRequest = S["DecisionRequest"];
export type StepMark = S["StepMark"];
export type ReviewCaseSummary = S["ReviewCaseSummary"];
export type NotificationOut = S["NotificationOut"];
export type NotificationList = S["NotificationList"];
export type TraceOut = S["TraceOut"];
export type AgentRunOut = S["AgentRunOut"];
export type AuditEntry = S["AuditEntry"];
export type AskResponse = S["AskResponse"];
export type SendNoticeResponse = S["SendNoticeResponse"];

/** The evidence assistant's saved output (cases.agent_output_json). Customers get only the first four fields. */
export type AgentOutput = {
  customer_summary?: string;
  suggestions?: string[];
  followups?: { item_ids: string[]; reason: string }[];
  source?: "agent" | "template";
  reviewer_brief?: string[];
  cited_statuses?: Record<string, string>;
  run_id?: string;
};
export type SellerOrder = S["SellerOrder"];

export type Mode = "general" | "research" | "simulation" | "troubleshooting";

export interface Profile {
  user_type: string;
  institution: string;
  domains: string[];
  preferences: Record<string, unknown>;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  email_verified: boolean;
  created_at: string;
  profile: Profile | null;
}

export interface Project {
  id: string;
  name: string;
  description: string;
  domain: string;
  created_at: string;
  updated_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  mode: Mode;
  project_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface Source {
  marker: string;
  document_id: string;
  filename: string;
  title: string;
  page_start: number;
  page_end: number;
  section: string;
  snippet: string;
}

export interface Citations {
  sources?: Source[];
  retrieved?: number;
  invalid?: string[];
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citations;
  model: string;
  created_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
  document_ids: string[];
}

export interface DocumentItem {
  id: string;
  filename: string;
  size_bytes: number;
  status: "processing" | "ready" | "failed";
  error: string;
  title: string;
  authors: string[];
  abstract: string;
  keywords: string[];
  doi: string;
  year: number | null;
  page_count: number;
  summary: Record<string, string>;
  project_id: string | null;
  created_at: string;
}

export interface CalcInputField {
  key: string;
  label: string;
  unit: string;
  units: string[];
  default: number | string | null;
  min: number | null;
  max: number | null;
  help: string;
  kind: "number" | "select";
  options: { value: string; label: string }[];
}

export interface CalculatorSummary {
  id: string;
  name: string;
  category: string;
  description: string;
  level: "educational" | "screening";
  tags: string[];
}

export interface CalculatorSpec extends CalculatorSummary {
  inputs: CalcInputField[];
  equations: string[];
  assumptions: string[];
  references: string[];
}

export interface CalcOutput {
  key: string;
  label: string;
  value: number | string;
  unit: string;
  primary: boolean;
}

export interface CalcResult {
  calculator_id: string;
  outputs: CalcOutput[];
  steps: { text: string; latex: string }[];
  warnings: string[];
  equations: string[];
  assumptions: string[];
  level: string;
}

export interface SavedCalculation {
  id: string;
  calculator_id: string;
  title: string;
  inputs: Record<string, unknown>;
  result: CalcResult;
  project_id: string | null;
  created_at: string;
}

export interface Domain {
  key: string;
  name: string;
  icon: string;
  topics: string[];
}

export interface PublicConfig {
  llm: { provider: string; model: string; configured: boolean };
  embedding: { provider: string; model: string; semantic: boolean };
  max_upload_mb: number;
  environment: string;
}

/**
 * Connections Hub API client — mirrors backend/app/connections/router.py.
 *
 * Credential payload types match the discriminated union on the server.
 * Only two variants are wired in for the first-pass UI (github-pat,
 * llm-anthropic); adding more is a schema + form-field change.
 */

import { api } from "./client";

export type ConnectionType =
  | "google-oauth"
  | "github-pat"
  | "wordpress-api"
  | "llm-anthropic"
  | "llm-openai"
  | "llm-ollama"
  | "storage-s3"
  | "custom-api-key";

export type HealthStatus = "unknown" | "ok" | "degraded" | "failed";

export interface ConnectionPublic {
  id: string;
  provider_type: ConnectionType;
  name: string;
  scope: string;
  health_status: HealthStatus;
  last_used_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConnectionCreateInput {
  name: string;
  scope?: string;
  credentials: CredentialPayload;
}

export type CredentialPayload =
  | { type: "github-pat"; token: string }
  | { type: "llm-anthropic"; api_key: string; base_url?: string | null }
  | { type: "llm-openai"; api_key: string; base_url?: string | null }
  | { type: "llm-ollama"; api_key?: string; base_url?: string | null }
  | {
      type: "google-oauth";
      client_id: string;
      client_secret: string;
      refresh_token: string;
    }
  | {
      type: "wordpress-api";
      site_url: string;
      username: string;
      application_password: string;
    }
  | { type: "custom-api-key"; api_key: string; base_url?: string | null };

export interface ConnectionTestResult {
  ok: boolean;
  detail: string;
  checked_at: string;
}

export function listConnections(): Promise<ConnectionPublic[]> {
  return api<ConnectionPublic[]>("/api/v1/connections");
}

export function createConnection(
  input: ConnectionCreateInput,
): Promise<ConnectionPublic> {
  return api<ConnectionPublic>("/api/v1/connections", {
    method: "POST",
    body: input,
  });
}

export function deleteConnection(id: string): Promise<void> {
  return api<void>(`/api/v1/connections/${id}`, { method: "DELETE" });
}

export function testConnection(id: string): Promise<ConnectionTestResult> {
  return api<ConnectionTestResult>(`/api/v1/connections/${id}/test`, {
    method: "POST",
  });
}

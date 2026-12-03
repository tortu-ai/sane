/**
 * Registry API client — mirrors backend/app/registry/router.py.
 */

import { api } from "./client";

export type AppType = "sane-app" | "wordpress";
export type AppStatus = "unknown" | "healthy" | "degraded" | "offline";

export interface RegisteredAppPublic {
  id: string;
  manifest_id: string;
  name: string;
  base_url: string;
  app_type: AppType;
  status: AppStatus;
  manifest: Record<string, unknown>;
  last_health_ok: boolean | null;
  last_health_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface RegisterAppInput {
  base_url: string;
}

export function listApps(): Promise<RegisteredAppPublic[]> {
  return api<RegisteredAppPublic[]>("/api/v1/registry");
}

export function registerApp(
  input: RegisterAppInput,
): Promise<RegisteredAppPublic> {
  return api<RegisteredAppPublic>("/api/v1/registry/register", {
    method: "POST",
    body: input,
  });
}

export function deleteApp(id: string): Promise<void> {
  return api<void>(`/api/v1/registry/${id}`, { method: "DELETE" });
}

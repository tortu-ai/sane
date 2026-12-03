/**
 * Workspace API client — mirrors backend/app/workspace/router.py.
 */

import { api } from "./client";

export type PublicationStatus = "succeeded" | "failed" | "skipped";

export interface PublishDestination {
  connection_id?: string | null;
  registered_app_id?: string | null;
}

export interface PublishRequest {
  post_id: string;
  destinations: PublishDestination[];
}

export interface PublicationAttemptPublic {
  id: string;
  post_id: string;
  connection_id: string | null;
  registered_app_id: string | null;
  status: PublicationStatus;
  external_id: string | null;
  external_url: string | null;
  detail: string;
  attempted_at: string;
}

export interface PublishResponse {
  post_id: string;
  attempts: PublicationAttemptPublic[];
}

export interface PlatformStatsPublic {
  source: string;
  label: string;
  views: number | null;
  subscribers: number | null;
  engagement: number | null;
  detail: string;
}

export interface AnalyticsResponse {
  rows: PlatformStatsPublic[];
}

export function publish(input: PublishRequest): Promise<PublishResponse> {
  return api<PublishResponse>("/api/v1/workspace/publish", {
    method: "POST",
    body: input,
  });
}

export function analytics(): Promise<AnalyticsResponse> {
  return api<AnalyticsResponse>("/api/v1/workspace/analytics");
}

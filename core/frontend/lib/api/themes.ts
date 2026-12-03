/**
 * Themes API client — mirrors backend/app/themes/router.py.
 */

import { api } from "./client";

export interface ThemePublic {
  id: string;
  name: string;
  description: string;
  tokens: Record<string, string>;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ThemeCreateInput {
  name: string;
  description?: string;
  tokens: Record<string, string>;
}

export function listThemes(): Promise<ThemePublic[]> {
  return api<ThemePublic[]>("/api/v1/themes");
}

export function getActiveTheme(): Promise<ThemePublic> {
  return api<ThemePublic>("/api/v1/themes/active");
}

export function createTheme(input: ThemeCreateInput): Promise<ThemePublic> {
  return api<ThemePublic>("/api/v1/themes", { method: "POST", body: input });
}

export function deleteTheme(id: string): Promise<void> {
  return api<void>(`/api/v1/themes/${id}`, { method: "DELETE" });
}

export function activateTheme(id: string): Promise<ThemePublic> {
  return api<ThemePublic>(`/api/v1/themes/${id}/activate`, { method: "POST" });
}

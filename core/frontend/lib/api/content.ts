/**
 * Content API client — mirrors backend/app/content/router.py
 * mounted at /api/v1/sane/content.
 */

import { api } from "./client";
import type { SanitizedHtml } from "@/lib/security/sanitized-html";

export type PostStatus = "draft" | "published" | "archived";

export interface TagPublic {
  id: string;
  name: string;
  created_at: string;
}

export interface PostPublic {
  id: string;
  slug: string;
  title: string;
  summary: string | null;
  body_markdown: string;
  /** Sanitized by the backend (PostPublic.body_html is SafeHtml). */
  body_html: SanitizedHtml;
  status: PostStatus;
  published_at: string | null;
  tags: TagPublic[];
  created_at: string;
  updated_at: string;
}

export interface PostCreateInput {
  slug: string;
  title: string;
  summary?: string | null;
  body_markdown?: string;
  body_html?: string;
  status?: PostStatus;
  tags?: string[];
}

export interface PostUpdateInput {
  slug?: string;
  title?: string;
  summary?: string | null;
  body_markdown?: string;
  body_html?: string;
  status?: PostStatus;
  tags?: string[];
}

export function listPosts(): Promise<PostPublic[]> {
  return api<PostPublic[]>("/api/v1/sane/content");
}

export function createPost(input: PostCreateInput): Promise<PostPublic> {
  return api<PostPublic>("/api/v1/sane/content", {
    method: "POST",
    body: input,
  });
}

export function updatePost(id: string, input: PostUpdateInput): Promise<PostPublic> {
  return api<PostPublic>(`/api/v1/sane/content/${id}`, {
    method: "PATCH",
    body: input,
  });
}

export function deletePost(id: string): Promise<void> {
  return api<void>(`/api/v1/sane/content/${id}`, { method: "DELETE" });
}

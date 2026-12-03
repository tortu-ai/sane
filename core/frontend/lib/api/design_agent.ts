/**
 * Design Agent API client — mirrors backend/app/plugins/builtin/design_agent_router.py.
 */

import { api } from "./client";

export interface ThemeTokensProposal {
  name: string;
  description: string;
  tokens: Record<string, string>;
}

export interface ChatResponse {
  proposal: ThemeTokensProposal;
}

export function designAgentChat(prompt: string): Promise<ChatResponse> {
  return api<ChatResponse>("/api/v1/plugins/design-agent/chat", {
    method: "POST",
    body: { prompt },
  });
}

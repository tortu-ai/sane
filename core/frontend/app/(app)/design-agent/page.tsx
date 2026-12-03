"use client";

import { useState } from "react";

import { Button } from "@tortu-ai/sane-ui/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@tortu-ai/sane-ui/ui/card";
import { Label } from "@tortu-ai/sane-ui/ui/label";
import { Textarea } from "@tortu-ai/sane-ui/ui/textarea";
import { ApiError } from "@/lib/api/client";
import {
  designAgentChat,
  type ThemeTokensProposal,
} from "@/lib/api/design_agent";
import { createTheme } from "@/lib/api/themes";
import { applyTokensToDocument } from "@tortu-ai/sane-ui/theme";

export default function DesignAgentPage() {
  const [prompt, setPrompt] = useState(
    "Dark with warm amber accents and slightly glassy surfaces.",
  );
  const [proposal, setProposal] = useState<ThemeTokensProposal | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);

  const onGenerate = async () => {
    setError(null);
    setSavedMessage(null);
    setLoading(true);
    try {
      const response = await designAgentChat(prompt);
      setProposal(response.proposal);
      applyTokensToDocument(response.proposal.tokens);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Agent call failed.");
    } finally {
      setLoading(false);
    }
  };

  const onSave = async () => {
    if (!proposal) return;
    setSaving(true);
    setError(null);
    try {
      await createTheme({
        name: proposal.name,
        description: proposal.description,
        tokens: proposal.tokens,
      });
      setSavedMessage(
        `Saved as "${proposal.name}". Open /themes to activate.`,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Save failed.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight">Design Agent</h1>
        <p className="text-muted-foreground mt-1">
          Describe the theme you want in plain language. The agent generates
          a token set, previews it live, and saves on confirmation.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Describe your theme</CardTitle>
          <CardDescription>
            Tone, colors, density, mood — the agent translates into OKLCH tokens.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="prompt">Prompt</Label>
            <Textarea
              id="prompt"
              rows={5}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
            />
          </div>
          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button onClick={() => void onGenerate()} disabled={loading}>
              {loading ? "Generating…" : "Generate preview"}
            </Button>
            {proposal ? (
              <Button
                variant="outline"
                onClick={() => void onSave()}
                disabled={saving}
              >
                {saving ? "Saving…" : "Save as theme"}
              </Button>
            ) : null}
          </div>
          {savedMessage ? (
            <p className="text-sm text-success">{savedMessage}</p>
          ) : null}
        </CardContent>
      </Card>

      {proposal ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">
              Preview: {proposal.name}
            </CardTitle>
            <CardDescription>{proposal.description}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-6 gap-1 md:grid-cols-12">
              {Object.entries(proposal.tokens).map(([key, value]) => (
                <div
                  key={key}
                  className="h-10 rounded border border-border"
                  style={{ backgroundColor: value }}
                  title={`${key}: ${value}`}
                />
              ))}
            </div>
            <details className="text-xs text-muted-foreground">
              <summary className="cursor-pointer">Token values</summary>
              <pre className="mt-2 overflow-auto rounded bg-muted p-3 font-mono">
                {JSON.stringify(proposal.tokens, null, 2)}
              </pre>
            </details>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}


import { requestJson, type TokenProvider } from "@/lib/api-client";

export type AIChatMessage = {
  role: "user" | "assistant";
  content: string;
};

export type AIChatResponse = {
  reply: string;
  read_only: boolean;
};

export type AIGeminiStatus = {
  model: string;
  status:
    | "not_tested"
    | "connected"
    | "rate_limited"
    | "temporarily_unavailable"
    | "error";
  last_checked: string | null;
  message: string;
  read_only: boolean;
};

export async function sendAIChatMessage(
  tokenProvider: TokenProvider,
  message: string,
  history: AIChatMessage[] = []
): Promise<AIChatResponse> {
  return requestJson<AIChatResponse>(
    tokenProvider,
    "/api/ai/chat",
    {
      method: "POST",
      body: JSON.stringify({
        message,
        history: history.slice(-12),
      }),
    }
  );
}

export async function getAIGeminiStatus(
  tokenProvider: TokenProvider
): Promise<AIGeminiStatus> {
  return requestJson<AIGeminiStatus>(
    tokenProvider,
    "/api/ai/status",
    {
      method: "GET",
    }
  );
}

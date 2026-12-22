import type { AIGeminiStatus } from "../services/ai-chat.js";

export function getGeminiStatusLabel(
  status: AIGeminiStatus["status"],
): string {
  switch (status) {
    case "connected":
      return "Connected";
    case "rate_limited":
      return "Rate limited";
    case "temporarily_unavailable":
      return "Temporarily unavailable";
    case "error":
      return "Connection error";
    default:
      return "Not tested";
  }
}

export function getGeminiStatusColor(
  status: AIGeminiStatus["status"],
): string {
  switch (status) {
    case "connected":
      return "bg-green-500";
    case "rate_limited":
      return "bg-amber-500";
    case "temporarily_unavailable":
    case "error":
      return "bg-red-500";
    default:
      return "bg-gray-400";
  }
}

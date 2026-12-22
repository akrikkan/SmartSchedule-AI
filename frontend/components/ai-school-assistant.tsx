
"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";

import { useAuth } from "@clerk/nextjs";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import {
  getGeminiStatusColor,
  getGeminiStatusLabel,
} from "@/lib/gemini-status";
import {
  getAIGeminiStatus,
  sendAIChatMessage,
  type AIChatMessage,
  type AIGeminiStatus,
} from "@/services/ai-chat";

// =======================================================
// SUGGESTED QUESTIONS
// =======================================================

const SUGGESTED_QUESTIONS = [
  "Show me the teacher information.",
  "Explain the teacher eligibility rules.",
  "Check replacement eligibility for today.",
  "Find teachers with approved qualifications.",
  "Show me the timetable information.",
  "Find teachers who are absent today.",
];

// =======================================================
// DEFAULT GEMINI STATUS
// =======================================================

const DEFAULT_STATUS: AIGeminiStatus = {
  model: "gemini-3.5-flash-lite",
  status: "not_tested",
  last_checked: null,
  message: "No Gemini request has completed yet.",
  read_only: true,
};

// =======================================================
// FORMAT STATUS TIME
// =======================================================

function formatStatusTime(value: string | null) {
  if (!value) return "Not checked yet";

  const parsed = new Date(value.replace(" ", "T"));

  if (Number.isNaN(parsed.getTime())) {
    return value;
  }

  return parsed.toLocaleString();
}

// =======================================================
// ASSISTANT MARKDOWN RENDERING
// =======================================================

function normalizeAssistantMarkdown(content: string): string {
  return content
    // Gemini sometimes escapes Markdown punctuation unnecessarily.
    .replace(/\\([\\`*_{}[\]()#+\-.!|>])/g, "$1")
    .replace(/&#x20;/gi, " ")
    .replace(/&nbsp;/gi, " ");
}

function AssistantMarkdown({ content }: { content: string }) {
  const normalized = normalizeAssistantMarkdown(content);

  return (
    <div className="space-y-2 break-words text-sm leading-6 [&_h1]:mt-3 [&_h1]:text-lg [&_h1]:font-bold [&_h2]:mt-3 [&_h2]:text-base [&_h2]:font-bold [&_h3]:mt-2 [&_h3]:font-semibold [&_p]:my-2 [&_ul]:my-2 [&_ul]:list-disc [&_ul]:space-y-1 [&_ul]:pl-5 [&_ol]:my-2 [&_ol]:list-decimal [&_ol]:space-y-1 [&_ol]:pl-5 [&_li]:pl-1 [&_strong]:font-semibold [&_blockquote]:border-l-2 [&_blockquote]:border-purple-300 [&_blockquote]:pl-3 [&_code]:rounded [&_code]:bg-gray-100 [&_code]:px-1 [&_code]:py-0.5 [&_code]:text-xs [&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:bg-gray-100 [&_pre]:p-3 [&_table]:w-full [&_table]:border-collapse [&_th]:border [&_th]:border-gray-200 [&_th]:bg-gray-50 [&_th]:p-2 [&_td]:border [&_td]:border-gray-200 [&_td]:p-2">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ ...props }) => (
            <a {...props} target="_blank" rel="noreferrer" className="text-purple-700 underline" />
          ),
        }}
      >
        {normalized}
      </ReactMarkdown>
    </div>
  );
}

// =======================================================
// MAIN AI ASSISTANT COMPONENT
// =======================================================

export function AISchoolAssistant() {
  const {
    isLoaded,
    isSignedIn,
    getToken,
  } = useAuth();

  // STATE
  // -------------------------------------------------------

  const [isOpen, setIsOpen] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [isCheckingStatus, setIsCheckingStatus] = useState(false);

  const [input, setInput] = useState("");

  const [messages, setMessages] = useState<AIChatMessage[]>([]);

  const [error, setError] = useState("");
  const [lastFailedMessage, setLastFailedMessage] = useState("");

  const [geminiStatus, setGeminiStatus] =
    useState<AIGeminiStatus>(DEFAULT_STATUS);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  // -------------------------------------------------------
  // CLERK TOKEN PROVIDER
  // -------------------------------------------------------

  const tokenProvider = useCallback(
    async () => getToken(),
    [getToken]
  );

  // =======================================================
  // SCROLL TO LATEST MESSAGE
  // =======================================================

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "end",
    });
  }, [messages, isLoading, isOpen]);

  // =======================================================
  // REFRESH LAST KNOWN GEMINI STATUS
  // =======================================================

  const refreshStatus = useCallback(async () => {
    if (!isLoaded || !isSignedIn) return;

    setIsCheckingStatus(true);

    try {
      const status = await getAIGeminiStatus(tokenProvider);

      setGeminiStatus(status);
    } catch {
      // Keep the previous status.
      // An authentication or network error does not prove
      // that Gemini itself is unavailable.
    } finally {
      setIsCheckingStatus(false);
    }
  }, [isLoaded, isSignedIn, tokenProvider]);

  // =======================================================
  // SEND MESSAGE
  // =======================================================

  async function handleSend(
    event?: FormEvent<HTMLFormElement>,
    suggestedMessage?: string,
    isRetry = false
  ) {
    event?.preventDefault();

    const message = (
      suggestedMessage ?? input
    ).trim();

    if (!message || isLoading) return;

    // When retrying, the failed user message is already
    // displayed. Do not add it a second time.
    const previousHistory = isRetry
      ? messages.slice(0, -1).slice(-12)
      : messages.slice(-12);

    setInput("");
    setError("");
    setIsLoading(true);

    if (!isRetry) {
      setLastFailedMessage("");

      setMessages((current) => [
        ...current,
        {
          role: "user",
          content: message,
        },
      ]);
    }

    try {
      const response = await sendAIChatMessage(
        tokenProvider,
        message,
        previousHistory
      );

      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          content: response.reply,
        },
      ]);

      setLastFailedMessage("");

      // The backend updates its Gemini status after
      // processing the actual chat request.
      void refreshStatus();

    } catch (err) {
      const errorMessage =
        err instanceof Error
          ? err.message
          : "Something went wrong. Please try again.";

      setError(errorMessage);
      setLastFailedMessage(message);

      // Check whether the failed request updated
      // the backend's last-known Gemini status.
      void refreshStatus();

    } finally {
      setIsLoading(false);
    }
  }

  // =======================================================
  // RETRY FAILED MESSAGE
  // =======================================================

  function handleRetry() {
    if (!lastFailedMessage || isLoading) return;

    void handleSend(
      undefined,
      lastFailedMessage,
      true
    );
  }

  // =======================================================
  // KEYBOARD HANDLING
  // =======================================================

  function handleKeyDown(
    event: KeyboardEvent<HTMLTextAreaElement>
  ) {
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault();

      void handleSend();
    }
  }

  // =======================================================
  // START NEW CONVERSATION
  // =======================================================

  function clearConversation() {
    if (isLoading) return;

    setMessages([]);
    setInput("");
    setError("");
    setLastFailedMessage("");
  }

  // =======================================================
  // OPEN / CLOSE CHATBOT
  // =======================================================

  function toggleAssistant() {
    const nextOpen = !isOpen;

    setIsOpen(nextOpen);

    // Refresh status only when opening the assistant.
    // This avoids calling setState directly inside
    // an effect and fixes the ESLint error.
    if (nextOpen) {
      void refreshStatus();
    }
  }

  // =======================================================
  // AUTHENTICATION CHECK
  // =======================================================

  if (!isLoaded || !isSignedIn) {
    return null;
  }

  // =======================================================
  // STATUS DISPLAY
  // =======================================================

  const statusText = getGeminiStatusLabel(geminiStatus.status);

  // =======================================================
  // RENDER
  // =======================================================

  return (
    <div className="fixed bottom-5 right-5 z-[100] flex flex-col items-end gap-3">

      {/* =================================================
          CHAT PANEL
      ================================================= */}

      {isOpen && (
        <section
          className="flex h-[min(720px,calc(100dvh-110px))] w-[min(440px,calc(100vw-24px))] flex-col overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-2xl dark:border-gray-700 dark:bg-gray-900"
          aria-label="SmartSchedule AI Assistant"
          aria-live="polite"
        >

          {/* HEADER */}

          <header className="flex items-center justify-between bg-[#3b2a60] px-4 py-4 text-white">

            <div className="flex min-w-0 items-center gap-3">

              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white/15 text-2xl">
                ✦
              </div>

              <div className="min-w-0">
                <h2 className="text-sm font-semibold">
                  SmartSchedule AI
                </h2>

                <p className="mt-0.5 text-xs text-purple-200">
                  School Administration Assistant
                </p>
              </div>

            </div>

            <div className="flex shrink-0 items-center gap-1">

              {/* NEW CONVERSATION */}

              <button
                type="button"
                onClick={clearConversation}
                disabled={isLoading}
                title="New conversation"
                aria-label="Start new conversation"
                className="rounded-lg px-2 py-2 text-sm text-white/90 transition hover:bg-white/15 disabled:opacity-40"
              >
                ↻
              </button>

              {/* CLOSE */}

              <button
                type="button"
                onClick={() => setIsOpen(false)}
                aria-label="Close assistant"
                className="rounded-lg px-2 py-2 text-lg text-white/90 transition hover:bg-white/15"
              >
                ×
              </button>

            </div>
          </header>

          {/* =================================================
              GEMINI STATUS
          ================================================= */}

          <div className="border-b border-gray-100 bg-purple-50 px-4 py-3 dark:border-gray-800 dark:bg-purple-950/30">

            <div className="flex items-center justify-between gap-2">

              <div className="flex min-w-0 items-center gap-2">

                <span
                  className={`h-2.5 w-2.5 shrink-0 rounded-full ${getGeminiStatusColor(geminiStatus.status)}`}
                />

                <span className="truncate text-xs font-semibold text-gray-800 dark:text-gray-100">
                  {statusText}
                </span>

              </div>

              <button
                type="button"
                onClick={() => void refreshStatus()}
                disabled={isCheckingStatus}
                title="Refresh last known Gemini status"
                aria-label="Refresh Gemini status"
                className="shrink-0 rounded-lg px-2 py-1 text-xs text-purple-800 transition hover:bg-purple-100 disabled:opacity-50 dark:text-purple-200 dark:hover:bg-purple-900"
              >
                {isCheckingStatus ? "Checking..." : "Refresh"}
              </button>

            </div>

            <div className="mt-1 flex flex-wrap items-center justify-between gap-1">

              <span className="text-[10px] text-purple-700 dark:text-purple-300">
                Model: {geminiStatus.model}
              </span>

              <span className="text-[10px] text-gray-500 dark:text-gray-400">
                Last request: {formatStatusTime(geminiStatus.last_checked)}
              </span>

            </div>

            <p className="mt-1 text-[10px] leading-4 text-gray-600 dark:text-gray-400">
              {geminiStatus.message}
            </p>

          </div>

          {/* READ-ONLY NOTICE */}

          <div className="border-b border-gray-100 bg-white px-4 py-2 text-center dark:border-gray-800 dark:bg-gray-900">

            <p className="text-[11px] text-purple-800 dark:text-purple-200">
              Read-only assistant · School records remain protected
            </p>

          </div>

          {/* =================================================
              MESSAGES
          ================================================= */}

          <div className="flex-1 space-y-4 overflow-y-auto bg-gray-50 p-4 dark:bg-gray-950">

            {/* EMPTY CONVERSATION */}

            {messages.length === 0 && (

              <div className="flex min-h-full flex-col justify-center">

                <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-purple-100 text-3xl text-[#3b2a60] dark:bg-purple-950 dark:text-purple-200">
                  ✦
                </div>

                <h3 className="text-center text-lg font-semibold text-gray-900 dark:text-white">
                  How can I help you?
                </h3>

                <p className="mx-auto mt-2 max-w-[270px] text-center text-sm leading-6 text-gray-500 dark:text-gray-400">
                  Ask me about teachers, qualifications,
                  assignments, timetable information and
                  replacement eligibility.
                </p>

                {/* SUGGESTED QUESTIONS */}

                <div className="mt-6 space-y-2">

                  {SUGGESTED_QUESTIONS.map((question) => (

                    <button
                      key={question}
                      type="button"
                      disabled={isLoading}
                      onClick={() => {
                        void handleSend(undefined, question);
                      }}
                      className="w-full rounded-xl border border-gray-200 bg-white px-3 py-3 text-left text-xs text-gray-700 transition hover:border-purple-400 hover:bg-purple-50 disabled:opacity-50 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-200 dark:hover:bg-purple-950/40"
                    >
                      {question}
                    </button>

                  ))}

                </div>

              </div>

            )}

            {/* MESSAGE LIST */}

            {messages.map((message, index) => {

              const isUser = message.role === "user";

              return (

                <div
                  key={`${index}-${message.role}`}
                  className={`flex ${
                    isUser ? "justify-end" : "justify-start"
                  }`}
                >

                  <div
                    className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-6 ${
                      isUser
                        ? "rounded-br-sm bg-[#3b2a60] text-white"
                        : "rounded-bl-sm border border-gray-200 bg-white text-gray-800 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100"
                    }`}
                  >

                    <div className="mb-1 text-[10px] font-semibold opacity-60">
                      {isUser ? "YOU" : "SMARTSCHEDULE AI"}
                    </div>

                    {isUser ? (
                      <p className="whitespace-pre-wrap break-words">
                        {message.content}
                      </p>
                    ) : (
                      <AssistantMarkdown content={message.content} />
                    )}

                  </div>

                </div>

              );
            })}

            {/* LOADING INDICATOR */}

            {isLoading && (

              <div className="flex justify-start">

                <div className="rounded-2xl rounded-bl-sm border border-gray-200 bg-white px-4 py-3 dark:border-gray-700 dark:bg-gray-900">

                  <div className="flex items-center gap-2">

                    <span className="h-2 w-2 animate-bounce rounded-full bg-purple-500" />

                    <span className="h-2 w-2 animate-bounce rounded-full bg-purple-500 [animation-delay:150ms]" />

                    <span className="h-2 w-2 animate-bounce rounded-full bg-purple-500 [animation-delay:300ms]" />

                    <span className="ml-1 text-xs text-gray-500">
                      SmartSchedule AI is thinking...
                    </span>

                  </div>

                </div>

              </div>

            )}

            <div ref={messagesEndRef} />

          </div>

          {/* =================================================
              ERROR AND RETRY
          ================================================= */}

          {error && (

            <div
              role="alert"
              className="border-t border-red-100 bg-red-50 px-4 py-3 dark:border-red-900 dark:bg-red-950/30"
            >

              <p className="text-xs leading-5 text-red-700 dark:text-red-300">
                {error}
              </p>

              {lastFailedMessage && (

                <button
                  type="button"
                  onClick={handleRetry}
                  disabled={isLoading}
                  className="mt-2 rounded-lg bg-red-100 px-3 py-1.5 text-xs font-semibold text-red-800 transition hover:bg-red-200 disabled:opacity-50 dark:bg-red-900/50 dark:text-red-200"
                >
                  Retry message
                </button>

              )}

            </div>

          )}

          {/* =================================================
              INPUT AREA
          ================================================= */}

          <form
            onSubmit={(event) => void handleSend(event)}
            className="border-t border-gray-200 bg-white p-3 dark:border-gray-800 dark:bg-gray-900"
          >

            <div className="flex items-end gap-2 rounded-xl border border-gray-200 bg-gray-50 p-2 focus-within:border-purple-400 dark:border-gray-700 dark:bg-gray-950">

              <textarea
                value={input}
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask SmartSchedule AI..."
                rows={1}
                maxLength={2000}
                disabled={isLoading}
                aria-label="Message"
                className="max-h-28 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-sm text-gray-800 outline-none placeholder:text-gray-400 disabled:opacity-50 dark:text-white"
              />

              <button
                type="submit"
                disabled={!input.trim() || isLoading}
                aria-label="Send message"
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#3b2a60] text-lg text-white transition hover:bg-[#4b3678] disabled:cursor-not-allowed disabled:opacity-40"
              >
                ↑
              </button>

            </div>

            <p className="mt-2 text-center text-[10px] text-gray-400">
              Enter to send · Shift + Enter for a new line
            </p>

          </form>

        </section>
      )}

      {/* =================================================
          FLOATING LAUNCHER
      ================================================= */}

      <button
        type="button"
        onClick={toggleAssistant}
        aria-label={
          isOpen
            ? "Close SmartSchedule AI"
            : "Open SmartSchedule AI"
        }
        className="flex h-14 w-14 items-center justify-center rounded-full bg-[#3b2a60] text-2xl text-white shadow-xl transition duration-200 hover:scale-105 hover:bg-[#4b3678] focus:outline-none focus:ring-4 focus:ring-purple-300"
      >
        {isOpen ? "×" : "✦"}
      </button>

    </div>
  );
}

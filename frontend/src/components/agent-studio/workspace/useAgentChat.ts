import { useCallback, useEffect, useRef, useState } from "react";
import { agentStudioApi, CustomAgent, ChatTurn } from "@/lib/api";
import {
  ChatMessage, Conversation, conversationStore, deriveTitle, newMessage,
} from "@/lib/agentConversations";

export type ChatPhase =
  | "idle" | "thinking" | "searching_kb" | "running_tools" | "calling_llm" | "formatting" | "complete" | "failed";

export const PHASE_LABEL: Record<ChatPhase, string> = {
  idle: "Idle",
  thinking: "Thinking…",
  searching_kb: "Searching knowledge base…",
  running_tools: "Executing tools…",
  calling_llm: "Calling LLM…",
  formatting: "Formatting response…",
  complete: "Completed",
  failed: "Failed",
};

const TYPEWRITER_CHARS_PER_TICK = 6;
const TYPEWRITER_TICK_MS = 16;

interface UseAgentChatArgs {
  agent: CustomAgent;
  conversation: Conversation | null;
  onChange: (conv: Conversation) => void;
  /** Optional linked project whose RAG index is merged with the agent KB. */
  projectId?: string | null;
}

/** Owns the message list + send/regenerate lifecycle for one conversation. */
export function useAgentChat({ agent, conversation, onChange, projectId }: UseAgentChatArgs) {
  const [messages, setMessages] = useState<ChatMessage[]>(conversation?.messages ?? []);
  const [phase, setPhase] = useState<ChatPhase>("idle");
  const [streamingId, setStreamingId] = useState<string | null>(null);
  const running = phase !== "idle" && phase !== "complete" && phase !== "failed";
  const phaseTimer = useRef<number | null>(null);
  const typeTimer = useRef<number | null>(null);
  const cancelled = useRef(false);

  // Re-sync when the active conversation switches
  useEffect(() => {
    setMessages(conversation?.messages ?? []);
    setPhase("idle");
    setStreamingId(null);
  }, [conversation?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const persist = useCallback((msgs: ChatMessage[]) => {
    if (!conversation) return;
    const updated: Conversation = {
      ...conversation,
      title: conversation.title === "New chat" && msgs[0]?.role === "user"
        ? deriveTitle(msgs[0].content) : conversation.title,
      messages: msgs,
    };
    conversationStore.save(updated);
    onChange(updated);
  }, [conversation, onChange]);

  const cyclePhases = useCallback(() => {
    // Optimistically advance status while the synchronous call is in flight.
    const order: ChatPhase[] = ["thinking", "searching_kb", "calling_llm"];
    let i = 0;
    setPhase(order[0]);
    phaseTimer.current = window.setInterval(() => {
      i = Math.min(i + 1, order.length - 1);
      setPhase(order[i]);
    }, 700);
  }, []);

  const stopTimers = () => {
    if (phaseTimer.current) { clearInterval(phaseTimer.current); phaseTimer.current = null; }
    if (typeTimer.current) { clearInterval(typeTimer.current); typeTimer.current = null; }
  };

  const typewriter = useCallback((msgId: string, full: string, finalize: (m: ChatMessage[]) => void) => {
    setStreamingId(msgId);
    let shown = 0;
    typeTimer.current = window.setInterval(() => {
      if (cancelled.current) { shown = full.length; }
      shown = Math.min(full.length, shown + TYPEWRITER_CHARS_PER_TICK);
      setMessages(prev => {
        const next = prev.map(m => m.id === msgId ? { ...m, content: full.slice(0, shown) } : m);
        if (shown >= full.length) {
          stopTimers();
          setStreamingId(null);
          setPhase("complete");
          finalize(next);
        }
        return next;
      });
    }, TYPEWRITER_TICK_MS);
  }, []);

  const runQuery = useCallback(async (query: string, baseMessages: ChatMessage[]) => {
    cancelled.current = false;
    const userMsg = newMessage("user", query);
    const assistantMsg = newMessage("assistant", "", { status: "thinking" });
    const withUser = [...baseMessages, userMsg, assistantMsg];
    setMessages(withUser);
    persist(withUser.map(m => m.id === assistantMsg.id ? { ...m, content: "" } : m));
    cyclePhases();

    const history: ChatTurn[] = baseMessages
      .filter(m => m.content && m.status !== "failed")
      .map(m => ({ role: m.role, content: m.content }));

    try {
      const res = await agentStudioApi.executeAgent(agent.id, {
        query, mode: "standalone", history, model: agent.model,
        project_id: projectId || undefined,
      });
      stopTimers();
      if (res.status === "failed") {
        setPhase("failed");
        const failed = withUser.map(m => m.id === assistantMsg.id
          ? { ...m, status: "failed" as const, content: res.error_message || "Execution failed.", error_message: res.error_message }
          : m);
        setMessages(failed);
        persist(failed);
        return;
      }
      if (res.status === "blocked") {
        setPhase("complete");
        const blocked = withUser.map(m => m.id === assistantMsg.id
          ? { ...m, status: "blocked" as const, content: res.response || "This request was blocked by the agent's guardrails." }
          : m);
        setMessages(blocked);
        persist(blocked);
        return;
      }
      setPhase("formatting");
      const meta: Partial<ChatMessage> = {
        status: "complete",
        sources: res.sources, tools_used: res.tools_used,
        token_count: res.token_count, cost: res.cost, latency_ms: res.latency_ms, model: res.model,
      };
      // attach metadata immediately, then type the content out
      setMessages(prev => prev.map(m => m.id === assistantMsg.id ? { ...m, ...meta } : m));
      typewriter(assistantMsg.id, res.response || "(empty response)", (finalMsgs) => {
        persist(finalMsgs.map(m => m.id === assistantMsg.id ? { ...m, ...meta, content: res.response || "" } : m));
      });
    } catch (err: any) {
      stopTimers();
      setPhase("failed");
      const failed = withUser.map(m => m.id === assistantMsg.id
        ? { ...m, status: "failed" as const, content: err.message || "Request failed.", error_message: err.message }
        : m);
      setMessages(failed);
      persist(failed);
    }
  }, [agent.id, agent.model, projectId, persist, cyclePhases, typewriter]);

  const send = useCallback((query: string) => {
    if (!query.trim() || running || !conversation) return;
    runQuery(query.trim(), messages);
  }, [running, conversation, messages, runQuery]);

  const regenerate = useCallback(() => {
    if (running || !conversation) return;
    // Drop the trailing assistant message and re-run the last user query
    const lastUserIdx = [...messages].reverse().findIndex(m => m.role === "user");
    if (lastUserIdx < 0) return;
    const idx = messages.length - 1 - lastUserIdx;
    const query = messages[idx].content;
    runQuery(query, messages.slice(0, idx));
  }, [running, conversation, messages, runQuery]);

  const stop = useCallback(() => { cancelled.current = true; }, []);

  useEffect(() => () => stopTimers(), []);

  return { messages, phase, running, streamingId, send, regenerate, stop };
}

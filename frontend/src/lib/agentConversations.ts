/**
 * Agent conversation store.
 *
 * Persists per-agent conversation threads in the browser (localStorage). The
 * public surface is a small CRUD interface so it can be swapped for a backend
 * store later without touching the workspace UI — only the `store` object below
 * needs to change.
 */
import { AgentExecuteResponse } from "@/lib/api";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: number;
  status?: "thinking" | "complete" | "failed" | "blocked";
  // Assistant execution metadata (mirrors AgentExecuteResponse)
  sources?: AgentExecuteResponse["sources"];
  tools_used?: AgentExecuteResponse["tools_used"];
  token_count?: number;
  cost?: number;
  latency_ms?: number;
  model?: string;
  error_message?: string;
}

export interface Conversation {
  id: string;
  agentId: string;
  title: string;
  pinned: boolean;
  createdAt: number;
  updatedAt: number;
  messages: ChatMessage[];
}

const KEY = (agentId: string) => `ckfe.agent.conversations.${agentId}`;
const uid = () => (crypto?.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);

function read(agentId: string): Conversation[] {
  try {
    const raw = localStorage.getItem(KEY(agentId));
    return raw ? (JSON.parse(raw) as Conversation[]) : [];
  } catch {
    return [];
  }
}

function write(agentId: string, list: Conversation[]): void {
  try {
    localStorage.setItem(KEY(agentId), JSON.stringify(list));
  } catch {
    /* quota / private mode — non-fatal */
  }
}

export const conversationStore = {
  list(agentId: string): Conversation[] {
    return read(agentId).sort((a, b) => {
      if (a.pinned !== b.pinned) return a.pinned ? -1 : 1;
      return b.updatedAt - a.updatedAt;
    });
  },

  get(agentId: string, id: string): Conversation | undefined {
    return read(agentId).find(c => c.id === id);
  },

  create(agentId: string, title = "New chat"): Conversation {
    const now = Date.now();
    const conv: Conversation = { id: uid(), agentId, title, pinned: false, createdAt: now, updatedAt: now, messages: [] };
    write(agentId, [conv, ...read(agentId)]);
    return conv;
  },

  save(conv: Conversation): void {
    const list = read(conv.agentId);
    const idx = list.findIndex(c => c.id === conv.id);
    conv.updatedAt = Date.now();
    if (idx >= 0) list[idx] = conv;
    else list.unshift(conv);
    write(conv.agentId, list);
  },

  rename(agentId: string, id: string, title: string): void {
    const list = read(agentId);
    const c = list.find(x => x.id === id);
    if (c) { c.title = title; c.updatedAt = Date.now(); write(agentId, list); }
  },

  togglePin(agentId: string, id: string): void {
    const list = read(agentId);
    const c = list.find(x => x.id === id);
    if (c) { c.pinned = !c.pinned; write(agentId, list); }
  },

  duplicate(agentId: string, id: string): Conversation | undefined {
    const src = read(agentId).find(c => c.id === id);
    if (!src) return undefined;
    const now = Date.now();
    const copy: Conversation = {
      ...src, id: uid(), title: `${src.title} (copy)`, pinned: false,
      createdAt: now, updatedAt: now,
      messages: src.messages.map(m => ({ ...m, id: uid() })),
    };
    write(agentId, [copy, ...read(agentId)]);
    return copy;
  },

  remove(agentId: string, id: string): void {
    write(agentId, read(agentId).filter(c => c.id !== id));
  },
};

export const newMessage = (role: ChatMessage["role"], content: string, extra: Partial<ChatMessage> = {}): ChatMessage => ({
  id: uid(),
  role,
  content,
  createdAt: Date.now(),
  ...extra,
});

/** Auto-derive a conversation title from its first user message. */
export const deriveTitle = (text: string): string => {
  const t = text.trim().replace(/\s+/g, " ");
  return t.length > 48 ? `${t.slice(0, 48)}…` : t || "New chat";
};

/** Group conversations into Today / Yesterday / This Week / Older buckets. */
export function groupByRecency(convs: Conversation[]): { label: string; items: Conversation[] }[] {
  const now = new Date();
  const startOfDay = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const dayMs = 86400000;
  const buckets: Record<string, Conversation[]> = { Pinned: [], Today: [], Yesterday: [], "This Week": [], Older: [] };
  for (const c of convs) {
    if (c.pinned) { buckets.Pinned.push(c); continue; }
    if (c.updatedAt >= startOfDay) buckets.Today.push(c);
    else if (c.updatedAt >= startOfDay - dayMs) buckets.Yesterday.push(c);
    else if (c.updatedAt >= startOfDay - 7 * dayMs) buckets["This Week"].push(c);
    else buckets.Older.push(c);
  }
  return ["Pinned", "Today", "Yesterday", "This Week", "Older"]
    .map(label => ({ label, items: buckets[label] }))
    .filter(g => g.items.length > 0);
}

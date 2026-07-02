/**
 * Per-agent workspace settings persisted in the browser (localStorage).
 *
 * Currently holds the agent's linked "project knowledge base" — the indexed
 * project whose RAG index is merged with the agent's own uploaded documents at
 * chat time. Kept separate from the conversation store so it survives across
 * conversations. Swap the storage backend here if a server-side store is added.
 */

const KEY = (agentId: string) => `ckfe.agent.projectKB.${agentId}`;

export function getLinkedProject(agentId: string): string | null {
  try {
    return localStorage.getItem(KEY(agentId)) || null;
  } catch {
    return null;
  }
}

export function setLinkedProject(agentId: string, projectId: string | null): void {
  try {
    if (projectId) localStorage.setItem(KEY(agentId), projectId);
    else localStorage.removeItem(KEY(agentId));
  } catch {
    /* quota / private mode — non-fatal */
  }
}

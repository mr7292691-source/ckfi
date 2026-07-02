import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Plus, Search, MoreHorizontal, Pin, PinOff, Pencil, Copy, Trash2, MessageSquare } from "lucide-react";
import { Conversation, groupByRecency } from "@/lib/agentConversations";

interface Props {
  conversations: Conversation[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  onRename: (id: string, title: string) => void;
  onTogglePin: (id: string) => void;
  onDuplicate: (id: string) => void;
  onDelete: (id: string) => void;
}

export function ConversationList({
  conversations, activeId, onSelect, onNew, onRename, onTogglePin, onDuplicate, onDelete,
}: Props) {
  const [search, setSearch] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  const groups = useMemo(() => {
    const filtered = search
      ? conversations.filter(c =>
          c.title.toLowerCase().includes(search.toLowerCase()) ||
          c.messages.some(m => m.content.toLowerCase().includes(search.toLowerCase())))
      : conversations;
    return groupByRecency(filtered);
  }, [conversations, search]);

  const commitRename = (id: string) => {
    if (draft.trim()) onRename(id, draft.trim());
    setEditingId(null);
  };

  return (
    <div className="flex flex-col h-full">
      <div className="p-3 space-y-2 border-b">
        <Button onClick={onNew} className="w-full gap-2" size="sm">
          <Plus className="w-4 h-4" /> New chat
        </Button>
        <div className="relative">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <Input value={search} onChange={e => setSearch(e.target.value)}
            placeholder="Search chats…" className="pl-8 h-8 text-xs" />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-3">
        {groups.length === 0 && (
          <p className="text-xs text-muted-foreground text-center py-8">No conversations yet.</p>
        )}
        {groups.map(group => (
          <div key={group.label}>
            <p className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground px-2 mb-1">{group.label}</p>
            <div className="space-y-0.5">
              {group.items.map(conv => (
                <div
                  key={conv.id}
                  className={`group flex items-center gap-1.5 rounded-md px-2 py-1.5 cursor-pointer text-sm
                    ${conv.id === activeId ? "bg-violet-500/15 text-violet-200" : "hover:bg-muted/60"}`}
                  onClick={() => onSelect(conv.id)}
                >
                  {conv.pinned ? <Pin className="w-3 h-3 shrink-0 text-violet-400" /> : <MessageSquare className="w-3 h-3 shrink-0 text-muted-foreground" />}
                  {editingId === conv.id ? (
                    <input
                      autoFocus
                      value={draft}
                      onChange={e => setDraft(e.target.value)}
                      onBlur={() => commitRename(conv.id)}
                      onKeyDown={e => { if (e.key === "Enter") commitRename(conv.id); if (e.key === "Escape") setEditingId(null); }}
                      onClick={e => e.stopPropagation()}
                      className="flex-1 bg-transparent border-b border-violet-400 outline-none text-sm"
                    />
                  ) : (
                    <span className="flex-1 truncate">{conv.title}</span>
                  )}
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild onClick={e => e.stopPropagation()}>
                      <button className="opacity-0 group-hover:opacity-100 text-muted-foreground hover:text-foreground">
                        <MoreHorizontal className="w-3.5 h-3.5" />
                      </button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end" onClick={e => e.stopPropagation()}>
                      <DropdownMenuItem onClick={() => { setEditingId(conv.id); setDraft(conv.title); }}>
                        <Pencil className="w-3.5 h-3.5 mr-2" /> Rename
                      </DropdownMenuItem>
                      <DropdownMenuItem onClick={() => onTogglePin(conv.id)}>
                        {conv.pinned ? <><PinOff className="w-3.5 h-3.5 mr-2" /> Unpin</> : <><Pin className="w-3.5 h-3.5 mr-2" /> Pin</>}
                      </DropdownMenuItem>
                      <DropdownMenuItem onClick={() => onDuplicate(conv.id)}>
                        <Copy className="w-3.5 h-3.5 mr-2" /> Duplicate
                      </DropdownMenuItem>
                      <DropdownMenuSeparator />
                      <DropdownMenuItem onClick={() => onDelete(conv.id)} className="text-destructive focus:text-destructive">
                        <Trash2 className="w-3.5 h-3.5 mr-2" /> Delete
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

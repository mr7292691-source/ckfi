import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Loader2, Send, Paperclip, Square } from "lucide-react";
import { agentStudioApi, CustomAgent } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

interface Props {
  agent: CustomAgent;
  running: boolean;
  onSend: (query: string) => void;
  onStop: () => void;
  onUploaded: () => void;
}

export function ChatInput({ agent, running, onSend, onStop, onUploaded }: Props) {
  const { toast } = useToast();
  const [value, setValue] = useState("");
  const [uploading, setUploading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);

  const submit = () => {
    if (!value.trim() || running) return;
    onSend(value.trim());
    setValue("");
    if (taRef.current) taRef.current.style.height = "auto";
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  const autoGrow = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setValue(e.target.value);
    e.target.style.height = "auto";
    e.target.style.height = `${Math.min(e.target.scrollHeight, 200)}px`;
  };

  const attach = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const doc = await agentStudioApi.uploadDocument(agent.id, file);
      toast({ title: "Added to knowledge base", description: `${doc.file_name} → ${doc.chunk_count} chunks` });
      onUploaded();
    } catch (err: any) {
      toast({ title: "Upload failed", description: err.message, variant: "destructive" });
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  return (
    <div className="border-t bg-background/80 backdrop-blur p-3">
      <div className="max-w-3xl mx-auto">
        <div className="flex items-end gap-2 rounded-xl border bg-card px-2 py-1.5 focus-within:border-violet-500/50">
          {!agent.is_template && (
            <>
              <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0" disabled={uploading}
                onClick={() => fileInput.current?.click()} title="Attach document to knowledge base">
                {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Paperclip className="w-4 h-4" />}
              </Button>
              <input ref={fileInput} type="file" className="hidden"
                accept=".pdf,.docx,.doc,.txt,.md,.pptx,.rtf,.log" onChange={attach} />
            </>
          )}
          <textarea
            ref={taRef}
            value={value}
            onChange={autoGrow}
            onKeyDown={onKeyDown}
            rows={1}
            placeholder={`Message ${agent.name}…`}
            className="flex-1 resize-none bg-transparent outline-none text-sm py-1.5 max-h-[200px]"
          />
          {running ? (
            <Button size="icon" variant="ghost" className="h-8 w-8 shrink-0" onClick={onStop} title="Stop">
              <Square className="w-4 h-4" />
            </Button>
          ) : (
            <Button size="icon" className="h-8 w-8 shrink-0" onClick={submit} disabled={!value.trim()} title="Send">
              <Send className="w-4 h-4" />
            </Button>
          )}
        </div>
        <p className="text-[10px] text-muted-foreground text-center mt-1.5">
          Enter to send · Shift+Enter for newline · grounded in this agent's knowledge base
        </p>
      </div>
    </div>
  );
}

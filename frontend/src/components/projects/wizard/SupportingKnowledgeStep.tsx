import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { FileText, Upload, Trash2 } from "lucide-react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

interface SupportingKnowledgeStepProps {
  data: any;
  updateData: (data: any) => void;
}

export const SupportingKnowledgeStep = ({
  data,
  updateData,
}: SupportingKnowledgeStepProps) => {
  const handleDocUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      const newDocs = Array.from(e.target.files).map((file) => ({
        file,
        type: "general",
        priority: "medium",
      }));
      updateData({
        supportingDocs: [...(data.supportingDocs || []), ...newDocs],
      });
    }
  };

  const removeDoc = (index: number) => {
    const updated = [...data.supportingDocs];
    updated.splice(index, 1);
    updateData({ supportingDocs: updated });
  };

  const updateDocType = (index: number, type: string) => {
    const updated = [...data.supportingDocs];
    updated[index].type = type;
    updateData({ supportingDocs: updated });
  };

  const updateDocPriority = (index: number, priority: string) => {
    const updated = [...data.supportingDocs];
    updated[index].priority = priority;
    updateData({ supportingDocs: updated });
  };

  return (
    <div className="space-y-6">
      <div>
        <Label htmlFor="adhoc-content">Ad-hoc Business Context</Label>
        <Textarea
          id="adhoc-content"
          placeholder="Add any business rules, constraints, or important notes about the application..."
          value={data.adHocContent || ""}
          onChange={(e) => updateData({ adHocContent: e.target.value })}
          className="mt-2 min-h-32"
        />
        <p className="text-sm text-muted-foreground mt-2">
          Free-text notes about business rules, technical constraints, or migration requirements
        </p>
      </div>

      <div className="border-t pt-6">
        <Label className="text-base font-semibold">Supporting Documents</Label>
        <p className="text-sm text-muted-foreground mt-1 mb-4">
          Upload data dictionaries, previous BRDs/FRDs, emails, meeting notes, or other relevant
          documentation
        </p>

        <div className="p-6 border-2 border-dashed rounded-lg hover:border-primary transition-smooth mb-4">
          <Input
            type="file"
            multiple
            accept=".pdf,.doc,.docx,.txt,.md,.msg,.eml"
            onChange={handleDocUpload}
            className="cursor-pointer"
          />
          <p className="text-sm text-muted-foreground mt-2">
            Accepted: PDF, Word, Text, Markdown, Email files
          </p>
        </div>

        {data.supportingDocs && data.supportingDocs.length > 0 && (
          <div className="space-y-3">
            {data.supportingDocs.map((doc: any, index: number) => (
              <div
                key={index}
                className="flex items-center gap-3 p-4 rounded-lg border bg-card"
              >
                <div className="w-10 h-10 rounded-lg bg-accent/10 flex items-center justify-center flex-shrink-0">
                  <FileText className="w-5 h-5 text-accent" />
                </div>
                <div className="flex-1 min-w-0">
                  <p className="font-medium text-sm truncate">{doc.file.name}</p>
                  <p className="text-xs text-muted-foreground">
                    {(doc.file.size / 1024).toFixed(1)} KB
                  </p>
                </div>
                <Select
                  value={doc.type}
                  onValueChange={(value) => updateDocType(index, value)}
                >
                  <SelectTrigger className="w-40">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="general">General</SelectItem>
                    <SelectItem value="data-dictionary">Data Dictionary</SelectItem>
                    <SelectItem value="brd">BRD</SelectItem>
                    <SelectItem value="frd">FRD</SelectItem>
                    <SelectItem value="tdd">TDD</SelectItem>
                    <SelectItem value="email">Email</SelectItem>
                    <SelectItem value="meeting-notes">Meeting Notes</SelectItem>
                  </SelectContent>
                </Select>
                <Select
                  value={doc.priority}
                  onValueChange={(value) => updateDocPriority(index, value)}
                >
                  <SelectTrigger className="w-32">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="low">Low</SelectItem>
                    <SelectItem value="medium">Medium</SelectItem>
                    <SelectItem value="high">High</SelectItem>
                  </SelectContent>
                </Select>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => removeDoc(index)}
                >
                  <Trash2 className="w-4 h-4 text-destructive" />
                </Button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

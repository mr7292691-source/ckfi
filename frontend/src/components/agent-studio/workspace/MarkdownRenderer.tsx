import { memo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkBreaks from "remark-breaks";
import rehypeHighlight from "rehype-highlight";
import { Check, Copy, AlertTriangle, X } from "lucide-react";
import "highlight.js/styles/github-dark.css";

/**
 * Rich markdown renderer for assistant messages — ChatGPT/Copilot-style.
 *
 *  • GitHub-flavoured markdown (tables, task lists, strikethrough, autolinks)
 *  • Syntax-highlighted code blocks with language label + copy button
 *  • Responsive tables, callout blockquotes, styled rules/links
 *  • Click-to-zoom images
 *
 * Memoised so streaming one message never re-renders completed ones.
 */

/** Recursively extract plain text from a hast node (for copy + image alt). */
function nodeText(node: any): string {
  if (!node) return "";
  if (node.type === "text") return node.value || "";
  if (Array.isArray(node.children)) return node.children.map(nodeText).join("");
  return "";
}

function CodeBlock({ language, code, children }: { language?: string; code: string; children: React.ReactNode }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    navigator.clipboard.writeText(code).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };
  return (
    <div className="relative group my-3 rounded-lg overflow-hidden border border-slate-700/60 bg-slate-900">
      <div className="flex items-center justify-between px-3 py-1.5 bg-slate-800/80 border-b border-slate-700/60">
        <span className="text-[10px] font-mono uppercase tracking-wide text-slate-400">{language || "code"}</span>
        <button onClick={copy} className="flex items-center gap-1 text-[11px] text-slate-400 hover:text-slate-100 transition-colors">
          {copied ? <><Check className="w-3 h-3" /> Copied</> : <><Copy className="w-3 h-3" /> Copy</>}
        </button>
      </div>
      <div className="overflow-x-auto text-xs">{children}</div>
    </div>
  );
}

function ZoomableImage({ src, alt }: { src?: string; alt?: string }) {
  const [zoom, setZoom] = useState(false);
  return (
    <>
      <img
        src={src} alt={alt || ""}
        className="rounded-lg max-w-full max-h-80 cursor-zoom-in my-2 border border-border"
        onClick={() => setZoom(true)}
      />
      {zoom && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-6 cursor-zoom-out"
          onClick={() => setZoom(false)}>
          <button className="absolute top-4 right-4 text-white/80 hover:text-white"><X className="w-6 h-6" /></button>
          <img src={src} alt={alt || ""} className="max-w-full max-h-full rounded-lg" />
        </div>
      )}
    </>
  );
}

export const MarkdownRenderer = memo(function MarkdownRenderer({ content }: { content: string }) {
  return (
    <div className="prose prose-sm prose-invert max-w-none
      prose-headings:font-semibold prose-h1:text-lg prose-h2:text-base prose-h3:text-sm
      prose-headings:mt-4 prose-headings:mb-2 prose-h1:mt-2
      prose-p:my-2 prose-p:leading-relaxed
      prose-ul:my-2 prose-ol:my-2 prose-li:my-1 prose-li:marker:text-muted-foreground
      prose-strong:font-semibold prose-strong:text-foreground
      prose-code:before:content-[''] prose-code:after:content-['']
      prose-code:bg-slate-800 prose-code:text-slate-200 prose-code:px-1.5 prose-code:py-0.5 prose-code:rounded prose-code:text-[0.8em] prose-code:font-normal
      prose-pre:bg-transparent prose-pre:p-0 prose-pre:m-0">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkBreaks]}
        rehypePlugins={[[rehypeHighlight, { detect: true, ignoreMissing: true }]]}
        components={{
          // Fenced code block → styled container with copy + language label
          pre({ node, children }) {
            const codeEl: any = node?.children?.find((c: any) => c.tagName === "code");
            const classes: string[] = (codeEl?.properties?.className as string[]) || [];
            const lang = classes.map(String).find(c => c.startsWith("language-"))?.replace("language-", "");
            return <CodeBlock language={lang} code={nodeText(codeEl)}><pre className="hljs p-3">{children}</pre></CodeBlock>;
          },
          // Responsive table
          table({ children }) {
            return (
              <div className="overflow-x-auto my-3 rounded-lg border border-border">
                <table className="w-full text-xs m-0">{children}</table>
              </div>
            );
          },
          th({ children }) { return <th className="bg-muted/60 px-2.5 py-1.5 text-left font-medium border-b border-border">{children}</th>; },
          td({ children }) { return <td className="px-2.5 py-1.5 border-b border-border/50 align-top">{children}</td>; },
          // Callout blockquote
          blockquote({ children }) {
            return (
              <div className="my-3 flex gap-2 rounded-r-lg border-l-4 border-amber-500/60 bg-amber-500/10 px-3 py-2 text-sm">
                <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
                <div className="[&>p]:my-0">{children}</div>
              </div>
            );
          },
          hr() { return <hr className="my-4 border-border" />; },
          a({ node, children, ...props }) {
            return <a target="_blank" rel="noopener noreferrer" className="text-blue-400 hover:underline" {...props}>{children}</a>;
          },
          img({ src, alt }) { return <ZoomableImage src={src as string} alt={alt} />; },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
});

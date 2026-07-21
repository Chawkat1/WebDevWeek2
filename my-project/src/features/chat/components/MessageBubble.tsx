import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { cn } from "@/lib/utils";
import { SourcePanel } from "@/features/chat/components/SourcePanel";
import type { Message } from "@/features/chat/hooks/useChat";

const markdownComponents: Components = {
  p: ({ ...props }) => <p className="mb-3 leading-relaxed last:mb-0" {...props} />,
  strong: ({ ...props }) => <strong className="font-semibold text-foreground" {...props} />,
  ul: ({ ...props }) => <ul className="mb-3 list-disc space-y-1 pl-5 last:mb-0" {...props} />,
  ol: ({ ...props }) => <ol className="mb-3 list-decimal space-y-1 pl-5 last:mb-0" {...props} />,
  li: ({ ...props }) => <li className="leading-relaxed" {...props} />,
  a: ({ ...props }) => (
    <a className="underline underline-offset-2 hover:text-primary" target="_blank" rel="noreferrer" {...props} />
  ),
  code: ({ ...props }) => (
    <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-[0.85em]" {...props} />
  ),
  pre: ({ ...props }) => (
    <pre className="mb-3 overflow-x-auto rounded-lg bg-muted p-3 font-mono text-[0.85em] last:mb-0" {...props} />
  ),
};

export function MessageBubble({ message }: { message: Message }) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[75%] rounded-xl bg-muted px-4 py-2 text-sm text-foreground">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className={cn("max-w-none text-sm text-foreground", !message.content && "text-muted-foreground")}>
      {message.sources?.length ? <SourcePanel sources={message.sources} /> : null}
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
        {message.content}
      </ReactMarkdown>
    </div>
  );
}

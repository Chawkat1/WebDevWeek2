import { ChevronRight } from "lucide-react";

import type { Source } from "@/features/chat/api/chatApi";

/** Collapsed by default, native <details>/<summary> -- no React state needed to track
 * open/closed, which matters because MessageBubble's handleCitationClick force-opens this from
 * plain DOM (`panel.open = true`) via the same data-attribute-scoped traversal it already uses to
 * find and highlight the target card, rather than reaching into React state across components. */
export function SourcePanel({ sources }: { sources: Source[] }) {
  return (
    <details data-sources-panel className="group">
      <summary className="flex w-fit cursor-pointer list-none items-center gap-1 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground [&::-webkit-details-marker]:hidden">
        <ChevronRight className="h-3 w-3 shrink-0 transition-transform duration-150 group-open:rotate-90" />
        Sources ({sources.length})
      </summary>
      <div className="mb-1 mt-1.5 flex flex-wrap gap-1.5">
        {sources.map((source, index) => (
          <span
            key={source.chunk_id}
            title={source.snippet}
            // Targeted by inline citation markers (MessageBubble.tsx's handleCitationClick) to
            // scroll-to-and-highlight the matching card -- a data attribute, not an id, since ids
            // would need to be globally unique across every message in the chat, while this only
            // ever needs to be found within its own message's DOM subtree (see data-message-root).
            data-source-index={index + 1}
            className="inline-flex max-w-[14rem] items-center gap-1 truncate rounded-md border border-border/60 bg-muted/50 px-2 py-1 text-xs text-muted-foreground transition-all duration-300"
          >
            <span className="font-medium text-foreground">{index + 1}</span>
            <span className="truncate">{source.section}</span>
            {source.page !== null && <span className="shrink-0">p.{source.page}</span>}
          </span>
        ))}
      </div>
    </details>
  );
}

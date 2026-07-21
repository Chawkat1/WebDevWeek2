import type { Source } from "@/features/chat/api/chatApi";

export function SourcePanel({ sources }: { sources: Source[] }) {
  return (
    <div className="mb-3 flex flex-wrap gap-1.5">
      {sources.map((source, index) => (
        <span
          key={source.chunk_id}
          title={source.snippet}
          className="inline-flex max-w-[14rem] items-center gap-1 truncate rounded-md border border-border/60 bg-muted/50 px-2 py-1 text-xs text-muted-foreground"
        >
          <span className="font-medium text-foreground">{index + 1}</span>
          <span className="truncate">{source.section}</span>
          {source.page !== null && <span className="shrink-0">p.{source.page}</span>}
        </span>
      ))}
    </div>
  );
}

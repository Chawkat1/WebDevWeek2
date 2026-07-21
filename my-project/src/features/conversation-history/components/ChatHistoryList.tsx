import { cn } from "@/lib/utils";
import type { ChatSummary } from "@/features/chat/api/chatApi";

function formatChatLabel(chat: ChatSummary): string {
  if (chat.title) return chat.title;
  return new Date(chat.created_at).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function ChatHistoryList({
  chats,
  activeChatId,
  onSelect,
}: {
  chats: ChatSummary[];
  activeChatId: string | null;
  onSelect: (chatId: string) => void;
}) {
  return (
    <nav className="flex-1 overflow-y-auto px-2 pb-3">
      {chats.map((chat) => (
        <button
          key={chat.id}
          type="button"
          onClick={() => onSelect(chat.id)}
          className={cn(
            "mb-1 w-full truncate rounded-md px-3 py-2 text-left text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
            chat.id === activeChatId && "bg-muted text-foreground",
          )}
        >
          {formatChatLabel(chat)}
        </button>
      ))}
    </nav>
  );
}

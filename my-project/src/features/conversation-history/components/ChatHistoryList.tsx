import { Trash2 } from "lucide-react";
import type { MouseEvent } from "react";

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
  onDelete,
}: {
  chats: ChatSummary[];
  activeChatId: string | null;
  onSelect: (chatId: string) => void;
  onDelete: (chatId: string) => void;
}) {
  const handleDelete = (event: MouseEvent, chatId: string) => {
    event.stopPropagation();
    if (window.confirm("Delete this chat? This can't be undone.")) {
      onDelete(chatId);
    }
  };

  return (
    <nav className="flex-1 overflow-y-auto px-2 pb-3">
      {chats.map((chat) => (
        <div key={chat.id} className="group relative">
          <button
            type="button"
            onClick={() => onSelect(chat.id)}
            className={cn(
              "mb-1 w-full truncate rounded-md px-3 py-2 pr-9 text-left text-sm text-muted-foreground transition-colors hover:bg-surface-hover hover:text-foreground",
              chat.id === activeChatId && "bg-surface-hover text-foreground",
            )}
          >
            {formatChatLabel(chat)}
          </button>
          <button
            type="button"
            aria-label="Delete chat"
            onClick={(event) => handleDelete(event, chat.id)}
            className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-muted-foreground opacity-0 transition-opacity hover:bg-destructive/10 hover:text-destructive group-hover:opacity-100"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>
      ))}
    </nav>
  );
}

import { Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { ChatHistoryList } from "@/features/conversation-history/components/ChatHistoryList";
import type { ChatSummary } from "@/features/chat/api/chatApi";

export function HistorySidebar({
  chats,
  activeChatId,
  onSelect,
  onNewChat,
  onDelete,
  open,
  onClose,
}: {
  chats: ChatSummary[];
  activeChatId: string | null;
  onSelect: (chatId: string) => void;
  onNewChat: () => void;
  onDelete: (chatId: string) => void;
  open: boolean;
  onClose: () => void;
}) {
  const handleSelect = (chatId: string) => {
    onClose();
    onSelect(chatId);
  };

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-30 bg-black/50 md:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex h-full w-64 shrink-0 flex-col border-r border-border/60 bg-surface-raised transition-transform md:static md:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="p-3">
          <Button variant="outline" className="w-full justify-start gap-2" onClick={onNewChat}>
            <Plus className="h-4 w-4" />
            New chat
          </Button>
        </div>
        <ChatHistoryList chats={chats} activeChatId={activeChatId} onSelect={handleSelect} onDelete={onDelete} />
      </aside>
    </>
  );
}

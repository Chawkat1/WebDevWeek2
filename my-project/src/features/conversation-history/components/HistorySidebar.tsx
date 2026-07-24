import { LogOut, Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { ChatHistoryList } from "@/features/conversation-history/components/ChatHistoryList";
import type { AuthUser } from "@/lib/auth-client";
import type { ChatSummary } from "@/features/chat/api/chatApi";

export function HistorySidebar({
  chats,
  activeChatId,
  onSelect,
  onNewChat,
  onDelete,
  open,
  onClose,
  user,
  onLogout,
}: {
  chats: ChatSummary[];
  activeChatId: string | null;
  onSelect: (chatId: string) => void;
  onNewChat: () => void;
  onDelete: (chatId: string) => void;
  open: boolean;
  onClose: () => void;
  user?: AuthUser | null;
  onLogout?: () => void;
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
        data-tour="sidebar"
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
        {user && (
          <div className="flex items-center gap-2 border-t border-border/60 p-3">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
              {(user.displayName || user.email).slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-medium text-foreground">{user.displayName}</div>
              <div className="truncate text-xs text-muted-foreground">{user.email}</div>
            </div>
            {onLogout && (
              <Button
                variant="ghost"
                size="icon"
                aria-label="Log out"
                onClick={onLogout}
                className="shrink-0 text-muted-foreground hover:text-foreground"
              >
                <LogOut className="h-4 w-4" />
              </Button>
            )}
          </div>
        )}
      </aside>
    </>
  );
}

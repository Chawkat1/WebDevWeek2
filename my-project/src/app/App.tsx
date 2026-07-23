import { Menu } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ChatPage } from "@/features/chat/components/ChatPage";
import { ErrorBanner } from "@/features/chat/components/ErrorBanner";
import { HistorySidebar } from "@/features/conversation-history/components/HistorySidebar";
import { useChatHistory } from "@/features/conversation-history/hooks/useChatHistory";

function App() {
  const { chats, activeChatId, sessionKey, error, startNewChat, selectChat, refreshChats, deleteChat, registerCreatedChat } =
    useChatHistory();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  return (
    <div className="flex h-svh w-full flex-col md:flex-row">
      <div className="flex items-center gap-2 border-b border-border/60 p-2 md:hidden">
        <Button
          variant="ghost"
          size="icon"
          aria-label="Toggle chat history"
          onClick={() => setSidebarOpen((open) => !open)}
        >
          <Menu className="h-4 w-4" />
        </Button>
      </div>
      <HistorySidebar
        chats={chats}
        activeChatId={activeChatId}
        onSelect={selectChat}
        onNewChat={startNewChat}
        onDelete={deleteChat}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />
      <div className="flex flex-1 flex-col">
        {error && chats.length === 0 && !activeChatId ? (
          <div className="flex flex-1 items-center justify-center p-4">
            <ErrorBanner message={error} />
          </div>
        ) : (
          <ChatPage
            key={sessionKey}
            chatId={activeChatId}
            onMessageSettled={refreshChats}
            onChatCreated={registerCreatedChat}
          />
        )}
      </div>
    </div>
  );
}

export default App;

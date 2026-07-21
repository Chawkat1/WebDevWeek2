import { ChatPage } from "@/features/chat/components/ChatPage";
import { ErrorBanner } from "@/features/chat/components/ErrorBanner";
import { HistorySidebar } from "@/features/conversation-history/components/HistorySidebar";
import { useChatHistory } from "@/features/conversation-history/hooks/useChatHistory";

function App() {
  const { chats, activeChatId, error, startNewChat, selectChat } = useChatHistory();

  return (
    <div className="flex h-svh w-full">
      <HistorySidebar chats={chats} activeChatId={activeChatId} onSelect={selectChat} onNewChat={startNewChat} />
      <div className="flex flex-1 flex-col">
        {activeChatId ? (
          <ChatPage key={activeChatId} chatId={activeChatId} />
        ) : (
          <div className="flex flex-1 items-center justify-center p-4">
            {error ? (
              <ErrorBanner message={error} />
            ) : (
              <p className="text-sm text-muted-foreground">Connecting...</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default App;

import { Menu } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ChatPage } from "@/features/chat/components/ChatPage";
import { ErrorBanner } from "@/features/chat/components/ErrorBanner";
import { LoginPage } from "@/features/auth/components/LoginPage";
import { useAuth } from "@/features/auth/hooks/useAuth";
import { HistorySidebar } from "@/features/conversation-history/components/HistorySidebar";
import { useChatHistory } from "@/features/conversation-history/hooks/useChatHistory";
import { OnboardingTourProvider } from "@/features/onboarding/components/OnboardingTourProvider";
import { TourManager } from "@/features/onboarding/components/TourManager";

function App() {
  const { user, ready: authReady, loginWithGoogle, logout } = useAuth();
  // Not just authReady: chat history must not fetch until there's actually a logged-in user
  // (authReady alone just means "the session check finished," which includes the "nobody's
  // logged in" outcome -- fetching then would still 401 pointlessly).
  const { chats, activeChatId, sessionKey, error, startNewChat, selectChat, refreshChats, deleteChat, registerCreatedChat } =
    useChatHistory(authReady && !!user);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // Wait for the page-load session check (restoring from the refresh cookie, or picking up a
  // Google-login redirect's token) to settle before deciding what to show -- otherwise a
  // logged-in user would flash the login screen for a moment on every reload.
  if (!authReady) {
    return <div className="flex h-svh w-full items-center justify-center bg-background" />;
  }

  if (!user) {
    return <LoginPage onGoogleLogin={loginWithGoogle} />;
  }

  return (
    <OnboardingTourProvider>
      <div className="flex h-svh w-full flex-col md:flex-row">
        <TourManager />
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
          user={user}
          onLogout={logout}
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
    </OnboardingTourProvider>
  );
}

export default App;

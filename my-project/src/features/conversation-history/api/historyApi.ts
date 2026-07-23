import { apiFetch } from "@/lib/api-client";
import type { ChatSummary, Feedback, Source, Version } from "@/features/chat/api/chatApi";

export interface MessageOut {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  status: "generating" | "complete" | "error";
  // Only ever present on a RAG-mode assistant message (see backend/schemas/chat.py's
  // MessageOut) -- absent/undefined for user messages and fallback-mode answers.
  sources?: Source[];
  // Only present once this message has actually been rated -- see backend/repositories/
  // chat_repository.py's _to_detail, which merges this in from the separate feedback
  // collection so the thumbs state survives a reload instead of resetting to blank.
  feedback?: Feedback | null;
  // Superseded versions only, oldest first -- absent/undefined for a message never regenerated.
  versions?: Version[];
}

export interface ChatDetail extends ChatSummary {
  messages: MessageOut[];
}

export function listChats(): Promise<ChatSummary[]> {
  return apiFetch<ChatSummary[]>("/chats");
}

export function getChat(chatId: string): Promise<ChatDetail> {
  return apiFetch<ChatDetail>(`/chats/${chatId}`);
}

export function deleteChat(chatId: string): Promise<void> {
  return apiFetch<void>(`/chats/${chatId}`, { method: "DELETE" });
}

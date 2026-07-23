import { apiFetch } from "@/lib/api-client";
import type { ChatSummary } from "@/features/chat/api/chatApi";

export interface MessageOut {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  status: "generating" | "complete" | "error";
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

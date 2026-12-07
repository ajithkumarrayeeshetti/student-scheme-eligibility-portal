import { axiosInstance } from "./axiosInstance";

export const chatbotApi = {
  ask: (payload) => axiosInstance.post("/api/chatbot/ask", payload),
  getHistory: () => axiosInstance.get("/api/chatbot/history"),
  clearHistory: () => axiosInstance.delete("/api/chatbot/history"),
};

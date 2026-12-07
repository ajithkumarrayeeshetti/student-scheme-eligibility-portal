import { useEffect, useRef, useState } from "react";
import { FiMessageSquare, FiX, FiSend } from "react-icons/fi";
import { chatbotApi } from "@/api/chatbot";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Feedback";
import { cn } from "@/lib/utils";
import { useToast } from "@/context/ToastContext";

export function ChatbotWidget() {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const bottomRef = useRef(null);
  const { toast } = useToast();

  useEffect(() => {
    if (open && messages.length === 0) {
      setLoadingHistory(true);
      chatbotApi
        .getHistory()
        .then(({ data }) => setMessages(data.messages.map((m) => ({ role: m.role, text: m.text }))))
        .catch(() => {})
        .finally(() => setLoadingHistory(false));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  async function handleSend(e) {
    e.preventDefault();
    const question = input.trim();
    if (!question || sending) return;

    setMessages((prev) => [...prev, { role: "user", text: question }]);
    setInput("");
    setSending(true);

    try {
      const { data } = await chatbotApi.ask({ message: question, top_k: 3 });
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: data.answer, referencedSchemes: data.referenced_schemes, grounded: data.grounded },
      ]);
    } catch (err) {
      toast({ title: "Chatbot error", description: "Could not get a response. Please try again.", variant: "error" });
      setMessages((prev) => prev.slice(0, -1));
    } finally {
      setSending(false);
    }
  }

  return (
    <>
      <button
        onClick={() => setOpen((v) => !v)}
        className="fixed bottom-5 right-5 z-40 flex h-14 w-14 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-lg hover:bg-primary/90"
        aria-label="Open chatbot"
      >
        {open ? <FiX size={22} /> : <FiMessageSquare size={22} />}
      </button>

      {open && (
        <div className="fixed bottom-24 right-5 z-40 flex h-[32rem] w-full max-w-sm flex-col rounded-lg border border-border bg-card shadow-xl">
          <div className="border-b border-border p-4">
            <h3 className="font-semibold">Scheme Assistant</h3>
            <p className="text-xs text-muted-foreground">Ask about eligibility, documents, deadlines, or benefits.</p>
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto p-4">
            {loadingHistory && (
              <div className="flex justify-center py-6">
                <Spinner size={20} />
              </div>
            )}
            {!loadingHistory && messages.length === 0 && (
              <p className="text-center text-sm text-muted-foreground">
                Try: "Am I eligible for engineering scholarships?" or "What documents do I need?"
              </p>
            )}
            {messages.map((m, i) => (
              <div key={i} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
                <div
                  className={cn(
                    "max-w-[85%] rounded-lg px-3 py-2 text-sm",
                    m.role === "user" ? "bg-primary text-primary-foreground" : "bg-muted text-foreground"
                  )}
                >
                  {m.text}
                  {m.referencedSchemes?.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {m.referencedSchemes.map((s) => (
                        <a
                          key={s.id}
                          href={`/schemes/${s.id}`}
                          className="rounded-full bg-background/60 px-2 py-0.5 text-xs underline"
                        >
                          {s.title}
                        </a>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {sending && (
              <div className="flex justify-start">
                <div className="rounded-lg bg-muted px-3 py-2">
                  <Spinner size={16} />
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          <form onSubmit={handleSend} className="flex gap-2 border-t border-border p-3">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Type your question..."
              className="flex-1 rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
            <Button type="submit" size="icon" loading={sending} disabled={!input.trim()}>
              <FiSend size={16} />
            </Button>
          </form>
        </div>
      )}
    </>
  );
}

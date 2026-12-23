import React, { useState } from 'react';
import { MessageSquare, Send, X } from 'lucide-react';
import { apiFetch } from '../api';
import { useAuth } from '../context/AuthContext';

interface Msg {
  from: 'bot' | 'user';
  text: string;
}

export const ChatbotDrawer: React.FC = () => {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<Msg[]>([
    {
      from: 'bot',
      text: 'Hello! Ask me how to submit a grievance, which department fits your issue, or the status of your own VOXORA complaints.',
    },
  ]);

  if (!user) return null;

  const send = async () => {
    const q = input.trim();
    if (!q || busy) return;
    setMessages((m) => [...m, { from: 'user', text: q }]);
    setInput('');
    setBusy(true);
    try {
      const res = await apiFetch<{ reply: string; analysis_mode: string }>('/api/ai/chat', {
        method: 'POST',
        body: JSON.stringify({ message: q, language: user.preferred_lang || 'en' }),
      });
      setMessages((m) => [...m, { from: 'bot', text: res.reply }]);
    } catch {
      setMessages((m) => [...m, { from: 'bot', text: 'Unable to reach assistant right now. Please try again.' }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {!open && (
        <button
          onClick={() => setOpen(true)}
          aria-label="Open VOXORA Assistant"
          className="fixed bottom-5 right-5 z-40 inline-flex items-center gap-2 px-4 h-11 rounded-full bg-[#0B1F3A] text-white text-[13px] font-medium shadow-sm hover:bg-[#1D4ED8] transition"
        >
          <MessageSquare className="w-4 h-4" strokeWidth={1.75} /> Assistant
        </button>
      )}
      {open && (
        <div className="fixed bottom-5 right-5 z-40 w-[340px] max-w-[calc(100vw-2.5rem)] h-[440px] rounded-[12px] bg-white border border-[#E2E8F0] shadow-md flex flex-col overflow-hidden">
          <div className="h-12 px-4 bg-[#0B1F3A] text-white flex items-center justify-between">
            <span className="text-[14px] font-semibold">VOXORA Assistant</span>
            <button onClick={() => setOpen(false)} aria-label="Close assistant" className="text-slate-300 hover:text-white">
              <X className="w-4 h-4" />
            </button>
          </div>
          <div className="flex-1 p-3 space-y-2.5 overflow-y-auto bg-[#F8FAFC]">
            {messages.map((m, i) => (
              <div
                key={i}
                className={`rounded-[10px] px-3 py-2 text-[13px] whitespace-pre-line ${
                  m.from === 'user'
                    ? 'bg-[#1D4ED8] text-white ml-8'
                    : 'bg-white border border-[#E2E8F0] text-[#0B1F3A] mr-6'
                }`}
              >
                {m.text}
              </div>
            ))}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
            className="p-2.5 border-t border-[#E2E8F0] flex gap-2 bg-white"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about your complaint..."
              className="flex-1 h-9 px-3 rounded-[8px] border border-[#E2E8F0] text-[13px]"
            />
            <button
              type="submit"
              disabled={busy}
              aria-label="Send message"
              className="w-9 h-9 rounded-[8px] bg-[#1D4ED8] text-white flex items-center justify-center disabled:opacity-50"
            >
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>
      )}
    </>
  );
};

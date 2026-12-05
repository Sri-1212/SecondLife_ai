import { useState } from 'react';
import type { FormEvent } from 'react';
import { refine, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { useToast } from '../context/ToastContext';
import type { RefineResponse, UserProfile } from '../types';
import { ErrorState } from './ErrorState';

interface ChatMessage {
  role: 'user' | 'assistant';
  text: string;
}

interface ChatBoxProps {
  itemId: string;
  profile: UserProfile;
  sessionId: string;
  onRefined: (response: RefineResponse) => void;
}

const QUICK_CHIPS = ['Cheaper', 'No drilling', 'Easier', 'For kids room'];

/** Refinement chat box with quick chips that updates profile and re-ranks ideas in place. */
export function ChatBox({ itemId, profile, sessionId, onRefined }: ChatBoxProps) {
  const { showErrorToast } = useToast();
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isSending, setIsSending] = useState(false);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  async function sendMessage(rawText: string) {
    const trimmed = rawText.trim();
    if (!trimmed || isSending) {
      return;
    }

    setErrorInfo(null);
    setMessages((prev) => [...prev, { role: 'user', text: trimmed }]);
    setInput('');
    setIsSending(true);

    try {
      const response = await refine(itemId, trimmed, profile, sessionId);
      setMessages((prev) => [...prev, { role: 'assistant', text: response.reply }]);
      onRefined(response);
    } catch (err) {
      setErrorInfo(toFriendlyError(err, 'Failed to refine ideas.'));
      showErrorToast(err, 'Failed to refine ideas.');
    } finally {
      setIsSending(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void sendMessage(input);
  }

  return (
    <section
      aria-label="Refine ideas chat"
      className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-bold text-stone-900">Tune these ideas</h2>
        <span className="text-xs text-stone-500">
          Budget: Rs. {Math.round(profile.budget_inr)} · Skill: {['Beginner', 'Intermediate', 'Advanced'][profile.skill] ?? 'Beginner'}
        </span>
      </div>
      <p className="mt-0.5 text-sm text-stone-600">
        Ask for adjustments like &ldquo;I don&apos;t have glue&rdquo; or pick a quick filter below.
      </p>

      {/* Quick chips */}
      <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Quick refinement options">
        {QUICK_CHIPS.map((chip) => (
          <button
            key={chip}
            type="button"
            disabled={isSending}
            onClick={() => void sendMessage(chip)}
            className="inline-flex min-h-[38px] items-center rounded-full border border-emerald-200 bg-emerald-50 px-3.5 py-1.5 text-xs font-semibold text-emerald-900 transition hover:border-emerald-400 hover:bg-emerald-100 disabled:opacity-60"
          >
            {chip}
          </button>
        ))}
      </div>

      {/* Chat message history */}
      {messages.length > 0 && (
        <div
          aria-live="polite"
          className="mt-4 max-h-48 space-y-2 overflow-y-auto rounded-xl border border-stone-100 bg-stone-50 p-3"
        >
          {messages.map((msg, idx) => (
            <div
              key={`${msg.role}-${idx}`}
              className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <p
                className={`max-w-[85%] rounded-xl px-3 py-2 text-sm ${
                  msg.role === 'user'
                    ? 'bg-emerald-700 text-white'
                    : 'border border-stone-200 bg-white text-stone-800'
                }`}
              >
                {msg.text}
              </p>
            </div>
          ))}
          {isSending && (
            <p className="text-xs font-medium text-stone-500">Re-ranking ideas…</p>
          )}
        </div>
      )}

      {errorInfo && (
        <div className="mt-3">
          <ErrorState
            title={errorInfo.title}
            message={errorInfo.message}
            kind={errorInfo.kind}
          />
        </div>
      )}

      {/* Message input form */}
      <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-2 sm:flex-row">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={isSending}
          placeholder="e.g. cheaper, no drilling, I don't have glue..."
          aria-label="Refinement message"
          className="min-h-[44px] flex-1 rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm text-stone-900 placeholder:text-stone-400 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-100"
        />
        <button
          type="submit"
          disabled={isSending || !input.trim()}
          className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-emerald-700 px-5 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {isSending ? 'Updating…' : 'Send'}
        </button>
      </form>
    </section>
  );
}

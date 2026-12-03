/** Optional AI assistant drawer (OpenAI function calling on the backend). */
import { ApiError, api } from '../api/client';
import type { ChatMessage, RoutePlan, TravelMode } from '../api/types';
import { store } from '../state/store';
import { esc, qs } from '../format';

export const chatHtml = `
  <details class="card chat" id="chat">
    <summary>Assistant <span class="badge">beta</span></summary>
    <ol class="chat-log" id="chat-log" aria-live="polite">
      <li class="msg assistant">Hi! Ask me for a clean route, today's air quality or the nearest Bilbaobizi station.</li>
    </ol>
    <form id="chat-form" class="chat-form">
      <input id="chat-input" maxlength="500" autocomplete="off" placeholder="e.g. Clean bike route from Moyúa to San Mamés" aria-label="Message" />
      <button class="btn small" type="submit">Send</button>
    </form>
  </details>`;

export function createChatPanel(root: HTMLElement, opts: { onPlan(plan: RoutePlan): void; currentMode(): TravelMode }) {
  const log = qs(root, '#chat-log');
  const form = qs<HTMLFormElement>(root, '#chat-form');
  const input = qs<HTMLInputElement>(root, '#chat-input');
  const history: ChatMessage[] = [];

  const append = (role: 'user' | 'assistant' | 'error', text: string) => {
    log.insertAdjacentHTML('beforeend', `<li class="msg ${role}">${esc(text)}</li>`);
    log.scrollTop = log.scrollHeight;
  };

  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    if (!store.isLoggedIn) {
      append('error', 'Please log in to use the assistant.');
      return;
    }
    input.value = '';
    append('user', text);
    history.push({ role: 'user', content: text });
    const button = qs<HTMLButtonElement>(form, 'button');
    button.disabled = true;
    try {
      const res = await api.chat(history.slice(-10), opts.currentMode());
      history.push({ role: 'assistant', content: res.reply });
      append('assistant', res.reply);
      if (res.routePlan) opts.onPlan(res.routePlan);
    } catch (err) {
      history.pop();
      const msg =
        err instanceof ApiError && err.code === 'ASSISTANT_DISABLED'
          ? 'The assistant is not configured on this server (OPENAI_API_KEY is empty).'
          : err instanceof ApiError
            ? err.message
            : 'The assistant is unavailable right now.';
      append('error', msg);
    } finally {
      button.disabled = false;
    }
  });
}

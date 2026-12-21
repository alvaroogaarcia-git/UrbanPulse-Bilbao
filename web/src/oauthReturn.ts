/** Handles the redirect back from a social sign-in: #/oauth?token=…&expiresIn=… or #/oauth?error=… */
import { api } from './api/client';
import { toast } from './format';
import { store } from './state/store';

const MESSAGES: Record<string, string> = {
  access_denied: "Sign-in didn't complete. You can try again or use another way to log in.",
  email_not_verified: 'An account with this email already exists. Log in with your password.',
  invalid_state: 'The sign-in link expired or was opened twice. Please try again.',
  provider_disabled: 'That sign-in option is not configured on this server.',
};

export async function completeOAuthReturn(): Promise<void> {
  if (!location.hash.startsWith('#/oauth')) return;
  const params = new URLSearchParams(location.hash.split('?')[1] ?? '');
  // Drop the token from the address bar and history straight away.
  history.replaceState(null, '', `${location.pathname}${location.search}#/login`);

  const error = params.get('error');
  const token = params.get('token');
  if (error || !token) {
    toast(MESSAGES[error ?? ''] ?? 'Sign-in failed. Please try again or use your email and password.', 'error');
    return;
  }
  try {
    const user = await api.meWithToken(token);
    store.login(token, user, Number(params.get('expiresIn') ?? 3600));
    toast(params.get('created') === 'true' ? `Welcome to UrbanPulse, ${user.displayName}!` : `Welcome back, ${user.displayName}!`, 'success');
    history.replaceState(null, '', `${location.pathname}${location.search}#/profile`);
  } catch {
    toast('Sign-in failed. Please try again.', 'error');
  }
}

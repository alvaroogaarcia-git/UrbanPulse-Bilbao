/** Handles the redirect back from a social sign-in: #/oauth?token=…&expiresIn=… or #/oauth?error=… */
import { api } from './api/client';
import { toast } from './format';
import { t, type Key } from './i18n';
import { store } from './state/store';

const MESSAGES: Record<string, Key> = {
  access_denied: 'oauth.denied',
  email_not_verified: 'oauth.emailNotVerified',
  invalid_state: 'oauth.invalidState',
  provider_disabled: 'oauth.disabled',
};

export async function completeOAuthReturn(): Promise<void> {
  if (!location.hash.startsWith('#/oauth')) return;
  const params = new URLSearchParams(location.hash.split('?')[1] ?? '');
  // Drop the token from the address bar and history straight away.
  history.replaceState(null, '', `${location.pathname}${location.search}#/login`);

  const error = params.get('error');
  const token = params.get('token');
  if (error || !token) {
    toast(t(MESSAGES[error ?? ''] ?? 'oauth.failed'), 'error');
    return;
  }
  try {
    const user = await api.meWithToken(token);
    store.login(token, user, Number(params.get('expiresIn') ?? 3600));
    toast(t(params.get('created') === 'true' ? 'login.welcomeNew' : 'login.welcomeBack', { name: user.displayName }), 'success');
    history.replaceState(null, '', `${location.pathname}${location.search}#/profile`);
  } catch {
    toast(t('oauth.failed'), 'error');
  }
}

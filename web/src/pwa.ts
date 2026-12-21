/**
 * Progressive Web App: installable (manifest + icons) and usable offline (service worker).
 * The service worker is registered only in production builds (nginx container), not by `vite dev`.
 */
import { qs, toast } from './format';
import { t } from './i18n';
import { store } from './state/store';

interface BeforeInstallPromptEvent extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

export function setupPwa() {
  // ---- offline banner ----
  const banner = qs(document, '#offline-banner');
  const sync = () => (banner.hidden = navigator.onLine);
  window.addEventListener('online', sync);
  window.addEventListener('offline', sync);
  sync();

  // ---- "Install app" button (Chrome / Edge / Android) ----
  const installBtn = qs<HTMLButtonElement>(document, '#nav-install');
  let deferred: BeforeInstallPromptEvent | null = null;
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferred = e as BeforeInstallPromptEvent;
    installBtn.hidden = false;
  });
  installBtn.addEventListener('click', async () => {
    if (!deferred) return;
    await deferred.prompt();
    await deferred.userChoice;
    deferred = null;
    installBtn.hidden = true;
  });
  window.addEventListener('appinstalled', () => (installBtn.hidden = true));

  // ---- service worker ----
  if (!('serviceWorker' in navigator) || !import.meta.env.PROD) return;
  window.addEventListener('load', () => {
    navigator.serviceWorker
      .register('/sw.js')
      .then((reg) => {
        reg.addEventListener('updatefound', () => {
          const sw = reg.installing;
          sw?.addEventListener('statechange', () => {
            if (sw.state === 'installed' && navigator.serviceWorker.controller) toast(t('app.updated'));
          });
        });
      })
      .catch(() => undefined);
  });

  // Personal API responses are cached for offline use: forget them when the user logs out.
  let wasLoggedIn = store.isLoggedIn;
  store.subscribe(() => {
    if (wasLoggedIn && !store.isLoggedIn) navigator.serviceWorker.controller?.postMessage({ type: 'logout' });
    wasLoggedIn = store.isLoggedIn;
  });
}

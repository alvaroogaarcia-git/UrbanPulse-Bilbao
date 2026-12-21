import './styles.css';
import { qs, toast } from './format';
import { LANGS, lang, setLang, t, translateDocument, type Lang } from './i18n';
import { setupPwa } from './pwa';
import { completeOAuthReturn } from './oauthReturn';
import { startRouter } from './router';
import { store } from './state/store';
import { createLoginView } from './views/loginView';
import { createMapView } from './views/mapView';
import { createProfileView } from './views/profileView';

translateDocument();
setupPwa();

const langSelect = qs<HTMLSelectElement>(document, '#lang-select');
langSelect.innerHTML = LANGS.map((l) => `<option value="${l.id}" ${l.id === lang ? 'selected' : ''}>${l.label}</option>`).join('');
langSelect.addEventListener('change', () => setLang(langSelect.value as Lang));

const mapEl = qs(document, '#view-map');
const loginEl = qs(document, '#view-login');
const profileEl = qs(document, '#view-profile');

const navLogin = qs(document, '#nav-login');
const navLogout = qs<HTMLButtonElement>(document, '#nav-logout');

function syncNav() {
  navLogin.hidden = store.isLoggedIn;
  navLogout.hidden = !store.isLoggedIn;
}
store.subscribe(syncNav);
syncNav();

navLogout.addEventListener('click', () => {
  store.logout();
  toast(t('app.loggedOut'));
  location.hash = '#/map';
});

// Finish a social sign-in (if we are coming back from Google/GitHub/Claude) before routing.
await completeOAuthReturn();
startRouter({
  map: { el: mapEl, view: createMapView(mapEl) },
  login: { el: loginEl, view: createLoginView(loginEl) },
  profile: { el: profileEl, view: createProfileView(profileEl) },
});

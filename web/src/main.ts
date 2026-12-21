import './styles.css';
import { qs, toast } from './format';
import { completeOAuthReturn } from './oauthReturn';
import { startRouter } from './router';
import { store } from './state/store';
import { createLoginView } from './views/loginView';
import { createMapView } from './views/mapView';
import { createProfileView } from './views/profileView';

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
  toast('Logged out');
  location.hash = '#/map';
});

// Finish a social sign-in (if we are coming back from Google/GitHub/Claude) before routing.
await completeOAuthReturn();
startRouter({
  map: { el: mapEl, view: createMapView(mapEl) },
  login: { el: loginEl, view: createLoginView(loginEl) },
  profile: { el: profileEl, view: createProfileView(profileEl) },
});

import { ApiError, api } from '../api/client';
import type { ProviderId } from '../api/types';
import * as simpleIcons from 'simple-icons';

/** Official brand marks from Simple Icons (CC0), in each brand's colour; initial letter if an icon is missing. */
type Icon = { path: string; hex: string } | undefined;
const icons = simpleIcons as unknown as Record<string, Icon>;
const BRAND: Record<ProviderId, Icon> = { google: icons.siGoogle, github: icons.siGithub, claude: icons.siClaude };
const brandIcon = (id: ProviderId, name: string) => {
  const i = BRAND[id];
  return i
    ? `<svg class="social-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="${i.path}" fill="#${i.hex}"/></svg>`
    : `<span class="social-icon social-letter" aria-hidden="true">${esc(name[0])}</span>`;
};
import { esc, qs, toast } from '../format';
import { store } from '../state/store';

export function createLoginView(root: HTMLElement) {
  root.innerHTML = `
    <div class="card auth">
      <section id="social" class="social" hidden aria-label="Sign in with another account">
        <div class="social-buttons" id="social-buttons"></div>
        <label class="check"><input type="checkbox" id="social-consent" checked />
          <span>If this creates a new account: keep my trip history to compute my CO₂ savings.</span></label>
        <p class="social-note">By continuing you accept the privacy policy. We receive only your name, email and an account id from the provider — never your password.</p>
        <div class="divider"><span>or use your email</span></div>
      </section>
      <div class="tabs" role="tablist">
        <button type="button" role="tab" class="tab active" data-tab="login" aria-selected="true">Log in</button>
        <button type="button" role="tab" class="tab" data-tab="register" aria-selected="false">Create account</button>
      </div>

      <form id="login-form" class="stack" data-panel="login">
        <label class="field"><span>Email</span><input name="email" type="email" autocomplete="email" required /></label>
        <label class="field"><span>Password</span><input name="password" type="password" autocomplete="current-password" required /></label>
        <button class="btn primary" type="submit">Log in</button>
      </form>

      <form id="register-form" class="stack" data-panel="register" hidden>
        <label class="field"><span>Name</span><input name="displayName" maxlength="80" autocomplete="nickname" required /></label>
        <label class="field"><span>Email</span><input name="email" type="email" autocomplete="email" required /></label>
        <label class="field"><span>Password <small>(min. 8 characters)</small></span><input name="password" type="password" minlength="8" maxlength="72" autocomplete="new-password" required /></label>
        <label class="check"><input type="checkbox" name="consentHistory" checked />
          <span>Keep my trip history to compute my CO₂ savings (you can turn this off or delete everything later).</span></label>
        <label class="check"><input type="checkbox" name="acceptPrivacyPolicy" required />
          <span>I accept the privacy policy: we store only my email, name, saved routes and trips I log, in the EU.</span></label>
        <button class="btn primary" type="submit">Create account</button>
      </form>
      <p class="form-error" id="auth-error" role="alert" hidden></p>
    </div>`;

  const errorEl = qs(root, '#auth-error');

  // Social sign-in: one button per provider configured on the server.
  void api
    .providers()
    .then(({ providers }) => {
      if (!providers.length) return;
      qs(root, '#social-buttons').innerHTML = providers
        .map((p) => `<button type="button" class="btn social-btn" data-provider="${esc(p.id)}">
            ${brandIcon(p.id, p.name)}Continue with ${esc(p.name)}</button>`)
        .join('');
      qs(root, '#social').hidden = false;
    })
    .catch(() => undefined); // providers are optional; email login still works

  qs(root, '#social-buttons').addEventListener('click', (ev) => {
    const btn = (ev.target as HTMLElement).closest<HTMLButtonElement>('button[data-provider]');
    if (!btn) return;
    const consent = qs<HTMLInputElement>(root, '#social-consent').checked;
    btn.disabled = true;
    location.assign(api.oauthStartUrl(btn.dataset.provider as ProviderId, consent));
  });
  const showError = (err: unknown) => {
    let msg = err instanceof ApiError ? err.message : 'Something went wrong';
    if (err instanceof ApiError && err.details?.length) {
      msg += ': ' + err.details.map((d) => `${d.field} ${d.issue}`).join('; ');
    }
    errorEl.innerHTML = esc(msg);
    errorEl.hidden = false;
  };

  root.querySelectorAll<HTMLButtonElement>('.tab').forEach((tab) =>
    tab.addEventListener('click', () => {
      root.querySelectorAll<HTMLButtonElement>('.tab').forEach((t) => {
        const active = t === tab;
        t.classList.toggle('active', active);
        t.setAttribute('aria-selected', String(active));
      });
      root.querySelectorAll<HTMLFormElement>('form[data-panel]').forEach((f) => (f.hidden = f.dataset.panel !== tab.dataset.tab));
      errorEl.hidden = true;
    }),
  );

  const done = (name: string) => {
    toast(`Welcome, ${name}!`, 'success');
    location.hash = '#/profile';
  };

  qs<HTMLFormElement>(root, '#login-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    errorEl.hidden = true;
    const fd = new FormData(ev.target as HTMLFormElement);
    try {
      const res = await api.login(String(fd.get('email')), String(fd.get('password')));
      store.login(res.accessToken, res.user, res.expiresIn);
      done(res.user.displayName);
    } catch (err) {
      showError(err);
    }
  });

  qs<HTMLFormElement>(root, '#register-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    errorEl.hidden = true;
    const f = ev.target as HTMLFormElement;
    if (!f.reportValidity()) return;
    const fd = new FormData(f);
    try {
      const res = await api.register({
        displayName: String(fd.get('displayName')),
        email: String(fd.get('email')),
        password: String(fd.get('password')),
        acceptPrivacyPolicy: true,
        consentHistory: fd.get('consentHistory') === 'on',
      });
      store.login(res.accessToken, res.user, res.expiresIn);
      done(res.user.displayName);
    } catch (err) {
      showError(err);
    }
  });

  return {
    onShow() {
      errorEl.hidden = true;
      if (store.isLoggedIn) location.hash = '#/profile';
    },
  };
}

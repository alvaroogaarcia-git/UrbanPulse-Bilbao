import { ApiError, api } from '../api/client';
import { esc, qs, toast } from '../format';
import { store } from '../state/store';

export function createLoginView(root: HTMLElement) {
  root.innerHTML = `
    <div class="card auth">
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

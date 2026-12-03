/** Minimal hash router: #/map · #/login · #/profile. Views stay mounted (the map keeps its state). */
export type RouteName = 'map' | 'login' | 'profile';

export interface View {
  onShow(): void;
}

export function startRouter(views: Record<RouteName, { el: HTMLElement; view: View }>) {
  const navigate = () => {
    const name = (location.hash.replace(/^#\/?/, '').split('?')[0] || 'map') as RouteName;
    const target: RouteName = name in views ? name : 'map';
    (Object.keys(views) as RouteName[]).forEach((n) => (views[n].el.hidden = n !== target));
    document.querySelectorAll<HTMLAnchorElement>('.nav a[data-route]').forEach((a) => {
      a.classList.toggle('active', a.dataset.route === target);
      if (a.dataset.route === target) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
    views[target].view.onShow();
  };
  window.addEventListener('hashchange', navigate);
  navigate();
}

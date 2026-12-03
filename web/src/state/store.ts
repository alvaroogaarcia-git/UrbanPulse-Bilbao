/** Session + cross-view state. Browser storage is optional (may be unavailable). */
import type { SavedRoute, User } from '../api/types';

const KEY = 'urbanpulse.session';

interface Session {
  token: string;
  user: User;
  expiresAt: number;
}

type Listener = () => void;

function readSession(): Session | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const s = JSON.parse(raw) as Session;
    return s.expiresAt > Date.now() ? s : null;
  } catch {
    return null;
  }
}

function writeSession(s: Session | null) {
  try {
    if (s) localStorage.setItem(KEY, JSON.stringify(s));
    else localStorage.removeItem(KEY);
  } catch {
    /* storage unavailable: keep the session in memory only */
  }
}

class Store {
  private session: Session | null = readSession();
  private listeners = new Set<Listener>();
  /** Saved route selected in the profile, to be drawn by the map view. */
  pendingRoute: SavedRoute | null = null;

  get token() {
    if (this.session && this.session.expiresAt <= Date.now()) this.logout();
    return this.session?.token ?? null;
  }
  get user() {
    return this.session?.user ?? null;
  }
  get isLoggedIn() {
    return this.token !== null;
  }

  login(token: string, user: User, expiresInS: number) {
    this.session = { token, user, expiresAt: Date.now() + expiresInS * 1000 - 30_000 };
    writeSession(this.session);
    this.emit();
  }

  setUser(user: User) {
    if (!this.session) return;
    this.session = { ...this.session, user };
    writeSession(this.session);
    this.emit();
  }

  logout() {
    if (!this.session) return;
    this.session = null;
    writeSession(null);
    this.emit();
  }

  subscribe(fn: Listener) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private emit() {
    this.listeners.forEach((fn) => fn());
  }
}

export const store = new Store();

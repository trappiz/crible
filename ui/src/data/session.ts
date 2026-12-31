// Single sign-on as the interface sees it (docs/SSO.md). Self-hosted only, and
// off by default: the server alone decides who may read what. This asks who is
// signed in, and goes back to the sign-in page when a session has ended.

export interface Session {
  name: string | null;
  email: string | null;
}

const RELOADED_KEY = "crible-sign-in-reload";
const RELOAD_AGAIN_MS = 60_000;

let leaving = false;

/** Loads the page again, which the server answers with its sign-in page at the
 *  same address, so the hash (the screen, the company) is still there after.
 *  Once a minute at most: if that did not help, the error is shown instead. */
function reloadToSignIn(): boolean {
  if (leaving) return true;
  try {
    const last = Number(sessionStorage.getItem(RELOADED_KEY));
    if (Date.now() - last < RELOAD_AGAIN_MS) return false;
    sessionStorage.setItem(RELOADED_KEY, String(Date.now()));
  } catch {
    return false; // nowhere to remember it: it could go round for ever
  }
  leaving = true;
  window.location.reload();
  return true;
}

/** fetch() for the API. The header is crible's own: the 401 of a proxy in
 *  front of it is an error like any other. */
export async function apiFetch(url: string, init?: RequestInit): Promise<Response> {
  const response = await (init ? fetch(url, init) : fetch(url));
  if (response.status === 401 && response.headers?.get("X-Crible-Sign-In") && reloadToSignIn()) {
    return new Promise<Response>(() => {}); // the page is going away: no error flashes by
  }
  return response;
}

/** Who is signed in; null when there is no sign-in, or nobody is. */
export async function session(): Promise<Session | null> {
  try {
    const response = await fetch("/auth/me");
    if (!response.ok) return null;
    const body = (await response.json()) as Partial<Session> & { enabled?: boolean };
    return body.enabled === true ? { name: body.name ?? null, email: body.email ?? null } : null;
  } catch {
    return null;
  }
}

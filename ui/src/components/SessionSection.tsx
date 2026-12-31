// Who is signed in, and the way out. Nothing at all unless the server has
// single sign-on turned on. A plain form: signing out is a page of the server.

import { useEffect, useState } from "react";
import { session, type Session } from "../data/session";

export function SessionSection() {
  const [who, setWho] = useState<Session | null>(null);

  useEffect(() => {
    let alive = true;
    void session().then((found) => alive && setWho(found));
    return () => {
      alive = false;
    };
  }, []);

  if (!who) return null;
  const label = who.name ?? who.email;
  return (
    <>
      <h2>Account</h2>
      <div className="view-body">
        <p>
          Signed in{label ? " as " : ""}
          {label && <strong>{label}</strong>}
          {who.name && who.email && <span className="meta"> {who.email}</span>}
        </p>
        <form method="post" action="/auth/logout">
          <button type="submit">Sign out</button>
        </form>
      </div>
    </>
  );
}

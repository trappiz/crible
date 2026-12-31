// Single sign-on in the interface: a session that ended goes back to the
// sign-in page once, never in a loop, and the account shows only when the
// server has a sign-in.

import { render, screen as rtl, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DEFAULT_APPEARANCE } from "../appearance";

const answer = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers });
const ENDED = () => answer(401, { detail: "not signed in" }, { "X-Crible-Sign-In": "required" });

const reload = vi.fn();
const settled = async (promise: Promise<unknown>) =>
  Promise.race([
    promise.then(() => "answered", () => "failed"),
    new Promise((resolve) => setTimeout(() => resolve("waiting"), 20)),
  ]);
/** The client of a page that has just been loaded. */
const loadPage = async () => {
  vi.resetModules();
  return (await import("../data/api-client")).apiClient;
};

beforeEach(() => {
  sessionStorage.clear();
  reload.mockReset();
  vi.stubGlobal("location", { ...window.location, hash: "#/company/AIR.PA", reload });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("a session that ended", () => {
  it("reloads the page once for all the calls under way, and shows no error", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ENDED()));
    const client = await loadPage();
    // every call of the client: one that is forgotten shows an error instead
    const calls = [
      client.status(), client.presets(), client.providers(), client.fields(), client.search("volvo"),
      client.screen("roe > 1", null, 1, 10), client.funnel(["roe > 1"]), client.exportCsv("roe > 1", null, []),
      client.company("AIR.PA"), client.prices("AIR.PA"), client.peerStats("AIR.PA", ["roic"]),
      client.requestFetch("AIR.PA"),
    ];
    expect(await Promise.all(calls.map(settled))).toEqual(calls.map(() => "waiting"));
    expect(reload).toHaveBeenCalledTimes(1);
    expect(window.location.hash).toBe("#/company/AIR.PA");
  });

  it("does not go round in circles: the second time is an error", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ENDED()));
    await settled((await loadPage()).status());
    await expect((await loadPage()).status()).rejects.toThrow(/401.*not signed in/);
    expect(reload).toHaveBeenCalledTimes(1);

    vi.useFakeTimers({ now: Date.now() + 61_000, toFake: ["Date"] });
    await settled((await loadPage()).status());
    expect(reload).toHaveBeenCalledTimes(2);
  });

  it("leaves the 401 of a proxy in front alone", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => answer(401, {})));
    await expect((await loadPage()).status()).rejects.toThrow(/401/);
    expect(reload).not.toHaveBeenCalled();
  });
});

describe("the account in the status view", () => {
  const show = async (me: () => Promise<Response>, mode = "api") => {
    vi.resetModules();
    vi.stubEnv("VITE_DATA_MODE", mode);
    const fetched = vi.fn(async (url: string) =>
      url === "/auth/me" ? me() : answer(200, { universe: 0, snapshot: false }),
    );
    vi.stubGlobal("fetch", fetched);
    const { StatusView } = await import("../components/StatusView");
    render(<StatusView pref="dark" onPref={() => {}} appearance={DEFAULT_APPEARANCE} onAppearance={() => {}} />);
    await waitFor(() => rtl.getByRole("heading", { name: "Appearance" }));
    await new Promise((resolve) => setTimeout(resolve, 20));
    return fetched;
  };
  afterEach(() => vi.unstubAllEnvs());

  it("names who is signed in and signs out with a POST", async () => {
    await show(async () => answer(200, { enabled: true, name: "Ada", email: "ada@example.com" }));
    expect(rtl.getByText("Ada")).toBeInTheDocument();
    expect(rtl.getByText("ada@example.com")).toBeInTheDocument();
    const form = rtl.getByRole("button", { name: "Sign out" }).closest("form")!;
    expect(form.getAttribute("action")).toBe("/auth/logout");
    expect(form.method).toBe("post");
  });

  it.each([
    ["is off", async () => answer(200, { enabled: false, name: null, email: null })],
    ["is unknown to an older server", async () => answer(404, { detail: "Not Found" })],
    ["is answered with a page", async () => new Response("<!doctype html>")],
    ["cannot be reached", async () => Promise.reject(new Error("offline"))],
  ])("shows nothing when the sign-in %s", async (_, me) => {
    await show(me as () => Promise<Response>);
    expect(rtl.queryByText("Account")).not.toBeInTheDocument();
    expect(rtl.queryByText("Sign out")).not.toBeInTheDocument();
  });

  it("is not even asked for on the hosted screener", async () => {
    const fetched = await show(async () => answer(200, { enabled: true, name: "Ada", email: null }), "static");
    expect(rtl.queryByText("Account")).not.toBeInTheDocument();
    expect(fetched.mock.calls.map(([url]) => url)).not.toContain("/auth/me");
  });
});

// Проксі для публічних даних Binance Futures.
// Durable Object з locationHint запускається в Європі, тож запит до Binance іде з європейської IP.
import { DurableObject } from "cloudflare:workers";

const ALLOWED = new Set(["fapi.binance.com", "api.binance.com", "www.binance.com", "www.cloudflare.com"]);

export class Fetcher extends DurableObject {
  async fetch(req) {
    const target = new URL(req.url).searchParams.get("u");
    let t;
    try { t = new URL(target); } catch { return new Response("bad url", { status: 400 }); }
    if (!ALLOWED.has(t.hostname)) return new Response("host not allowed", { status: 400 });
    const r = await fetch(t.toString(), { headers: { "user-agent": "Mozilla/5.0 crypto-data" } });
    return new Response(r.body, {
      status: r.status,
      headers: { "content-type": r.headers.get("content-type") || "application/json" },
    });
  }
}

export default {
  async fetch(req, env) {
    const p = new URL(req.url).searchParams;
    if (!env.PROXY_KEY || p.get("k") !== env.PROXY_KEY) return new Response("forbidden", { status: 403 });
    const region = ["weur", "eeur"].includes(p.get("r")) ? p.get("r") : "eeur";
    const stub = env.FETCHER.get(env.FETCHER.idFromName("f-" + region), { locationHint: region });
    return stub.fetch(req);
  },
};

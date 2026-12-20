import assert from "node:assert/strict";
import { test } from "node:test";
import { createApp } from "../src/app";

async function withServer(run: (base: string) => Promise<void>): Promise<void> {
  const server = createApp().listen(0);
  try {
    const address = server.address();
    assert.ok(address && typeof address === "object");
    await run(`http://127.0.0.1:${address.port}`);
  } finally {
    server.close();
  }
}

test("weather.standard", async () => {
  await withServer(async (base) => {
    const body = new URLSearchParams({ city: "Tokyo" });
    const search = await fetch(`${base}/search`, { method: "POST", body, redirect: "manual" });
    assert.equal(search.status, 302);
    assert.ok((await (await fetch(`${base}/weather/Tokyo`)).text()).includes("Sunny"));
    assert.ok((await (await fetch(`${base}/history`)).text()).includes("Tokyo"));
    const missing = new URLSearchParams({ city: "Atlantis" });
    assert.equal((await fetch(`${base}/search`, { method: "POST", body: missing })).status, 404);
  });
});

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

test("weather.basic", async () => {
  await withServer(async (base) => {
    const ok = new URLSearchParams({ city: "Tokyo" });
    const response = await fetch(`${base}/weather`, { method: "POST", body: ok });
    assert.equal(response.status, 200);
    assert.ok((await response.text()).includes("Sunny"));
    const missing = new URLSearchParams({ city: "Atlantis" });
    assert.equal((await fetch(`${base}/weather`, { method: "POST", body: missing })).status, 404);
  });
});

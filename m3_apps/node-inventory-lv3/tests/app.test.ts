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

test("inventory.extended", async () => {
  await withServer(async (base) => {
    const body = new URLSearchParams({ name: "sample-item", stock: "5", threshold: "3" });
    assert.equal((await fetch(`${base}/items`, { method: "POST", body, redirect: "manual" })).status, 302);
    const received = new URLSearchParams({ action: "in", quantity: "4" });
    assert.equal((await fetch(`${base}/items/1/stock`, { method: "POST", body: received })).status, 200);
    const insufficient = new URLSearchParams({ action: "out", quantity: "99" });
    assert.equal((await fetch(`${base}/items/1/stock`, { method: "POST", body: insufficient })).status, 400);
    assert.equal((await fetch(`${base}/items/999`)).status, 404);
  });
});

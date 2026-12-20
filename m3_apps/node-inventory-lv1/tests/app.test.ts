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

test("inventory.basic", async () => {
  await withServer(async (base) => {
    assert.equal((await fetch(`${base}/`)).status, 200);
    const body = new URLSearchParams({ name: "sample-item", stock: "5" });
    assert.equal((await fetch(`${base}/items`, { method: "POST", body, redirect: "manual" })).status, 302);
    assert.ok((await (await fetch(`${base}/`)).text()).includes("sample-item"));
    const invalid = new URLSearchParams({ name: "sample-item", stock: "-1" });
    assert.equal((await fetch(`${base}/items`, { method: "POST", body: invalid, redirect: "manual" })).status, 400);
  });
});

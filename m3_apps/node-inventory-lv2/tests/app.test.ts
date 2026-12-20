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

test("inventory.standard", async () => {
  await withServer(async (base) => {
    const body = new URLSearchParams({ name: "sample-item", stock: "3", threshold: "5" });
    assert.equal((await fetch(`${base}/items/new`, { method: "POST", body, redirect: "manual" })).status, 302);
    assert.ok((await (await fetch(`${base}/`)).text()).includes("sample-item"));
    const invalid = new URLSearchParams({ name: "sample-item", stock: "3", threshold: "-1" });
    assert.equal((await fetch(`${base}/items/new`, { method: "POST", body: invalid, redirect: "manual" })).status, 400);
    assert.equal((await fetch(`${base}/items/999/edit`)).status, 404);
  });
});

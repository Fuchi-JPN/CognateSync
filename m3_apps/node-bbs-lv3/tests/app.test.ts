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

test("bbs.extended", async () => {
  await withServer(async (base) => {
    const thread = new URLSearchParams({ title: "sample-thread" });
    assert.equal((await fetch(`${base}/threads/new`, { method: "POST", body: thread, redirect: "manual" })).status, 302);
    const reply = new URLSearchParams({ name: "alice", message: "sample-reply" });
    assert.equal((await fetch(`${base}/threads/1/replies`, { method: "POST", body: reply, redirect: "manual" })).status, 302);
    assert.equal((await fetch(`${base}/threads/1/close`, { method: "POST", body: new URLSearchParams() })).status, 200);
    assert.equal((await fetch(`${base}/threads/1/replies`, { method: "POST", body: reply, redirect: "manual" })).status, 400);
    assert.equal((await fetch(`${base}/threads/1/reopen`, { method: "POST", body: new URLSearchParams() })).status, 200);
    assert.equal((await fetch(`${base}/threads/999`)).status, 404);
  });
});

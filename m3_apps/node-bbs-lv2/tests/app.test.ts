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

test("bbs.standard", async () => {
  await withServer(async (base) => {
    const thread = new URLSearchParams({ title: "sample-thread" });
    assert.equal((await fetch(`${base}/threads/new`, { method: "POST", body: thread, redirect: "manual" })).status, 302);
    assert.ok((await (await fetch(`${base}/`)).text()).includes("sample-thread"));
    const reply = new URLSearchParams({ name: "alice", message: "sample-reply" });
    assert.equal((await fetch(`${base}/threads/1/replies`, { method: "POST", body: reply, redirect: "manual" })).status, 302);
    assert.ok((await (await fetch(`${base}/threads/1`)).text()).includes("sample-reply"));
    const invalid = new URLSearchParams({ title: "" });
    assert.equal((await fetch(`${base}/threads/new`, { method: "POST", body: invalid, redirect: "manual" })).status, 400);
  });
});

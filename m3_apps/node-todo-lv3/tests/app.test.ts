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

test("todo.extended", async () => {
  await withServer(async (base) => {
    const body = new URLSearchParams({ title: "sample-task" });
    assert.equal((await fetch(`${base}/tasks`, { method: "POST", body, redirect: "manual" })).status, 302);
    assert.equal((await fetch(`${base}/tasks/1`)).status, 200);
    const ok = new URLSearchParams({ new_status: "in_progress" });
    assert.equal((await fetch(`${base}/tasks/1/status`, { method: "POST", body: ok })).status, 200);
    const bad = new URLSearchParams({ new_status: "archived" });
    assert.equal((await fetch(`${base}/tasks/1/status`, { method: "POST", body: bad })).status, 400);
    assert.equal((await fetch(`${base}/tasks/999`)).status, 404);
  });
});

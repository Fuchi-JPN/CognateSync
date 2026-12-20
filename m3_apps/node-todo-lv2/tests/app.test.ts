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

test("todo.standard", async () => {
  await withServer(async (base) => {
    const body = new URLSearchParams({ title: "sample-task", priority: "high", due_date: "2999-01-01" });
    assert.equal((await fetch(`${base}/tasks/new`, { method: "POST", body, redirect: "manual" })).status, 302);
    assert.ok((await (await fetch(`${base}/`)).text()).includes("sample-task"));
    const invalid = new URLSearchParams({ title: "sample-task", due_date: "2000-01-01" });
    assert.equal((await fetch(`${base}/tasks/new`, { method: "POST", body: invalid, redirect: "manual" })).status, 400);
    assert.equal((await fetch(`${base}/tasks/999/edit`)).status, 404);
  });
});

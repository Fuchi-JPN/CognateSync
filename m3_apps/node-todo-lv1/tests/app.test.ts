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

test("todo.basic", async () => {
  await withServer(async (base) => {
    assert.equal((await fetch(`${base}/`)).status, 200);
    const body = new URLSearchParams({ title: "sample-task" });
    const created = await fetch(`${base}/tasks`, { method: "POST", body, redirect: "manual" });
    assert.equal(created.status, 302);
    assert.ok((await (await fetch(`${base}/`)).text()).includes("sample-task"));
    const empty = new URLSearchParams({ title: "  " });
    const rejected = await fetch(`${base}/tasks`, { method: "POST", body: empty, redirect: "manual" });
    assert.equal(rejected.status, 400);
  });
});

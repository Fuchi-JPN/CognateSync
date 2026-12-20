import assert from "node:assert/strict";
import { test } from "node:test";
import fs from "node:fs";
import path from "node:path";
import { createApp } from "../src/app";

const isJa = process.env.COGNATESYNC_LANG === "ja";

test("gui", { skip: !isJa }, async () => {
  const server = createApp().listen(0);
  try {
    const address = server.address();
    assert.ok(address && typeof address === "object");
    const response = await fetch(`http://127.0.0.1:${address.port}/`);
    const html = await response.text();
    const catalog = JSON.parse(
      fs.readFileSync(path.join(process.cwd(), "locales", "ja.json"), "utf-8"),
    ) as { messages: Array<{ key: string; text: string }> };
    const keys = ["app.title", "spec.message.m001"];
    for (const item of catalog.messages) {
      if (keys.includes(item.key) && !item.text.includes("{")) {
        assert.ok(html.includes(item.text));
      }
    }
  } finally {
    server.close();
  }
});

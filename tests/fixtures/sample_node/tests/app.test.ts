import assert from "node:assert/strict";
import { test } from "node:test";
import { t } from "../src/i18n";

test("inventory.title", () => {
  assert.ok(t("inventory.title").length > 0);
});

test("inventory.delete_confirm", () => {
  assert.ok(t("inventory.delete_confirm", { count: 2 }).length > 0);
});

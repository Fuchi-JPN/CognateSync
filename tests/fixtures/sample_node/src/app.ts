import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

export function createApp(): express.Express {
  const app = express();
  const env = nunjucks.configure(path.join(process.cwd(), "src", "templates"), {
    autoescape: true,
    express: app,
  });
  env.addGlobal("t", t);
  app.get("/", (_req, res) => {
    // The title is resolved through the message catalog.
    res.render("index.njk", { title: t("inventory.title") });
  });
  app.get("/health", (_req, res) => {
    res.json({ status: "ok" });
  });
  return app;
}

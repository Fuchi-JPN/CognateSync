import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Memo = { id: number; title: string; body: string; createdAt: string };

export function createApp(): express.Express {
  const app = express();
  const env = nunjucks.configure(path.join(process.cwd(), "src", "templates"), {
    autoescape: true,
    express: app,
  });
  env.addGlobal("t", t);
  app.use(express.urlencoded({ extended: false }));
  const memos: Memo[] = [];
  let nextId = 1;

  app.get("/", (req, res) => {
    const saved = req.query.saved === "1";
    res.render("index.njk", { memos: [...memos].reverse(), saved, error: null });
  });
  app.post("/memos", (req, res) => {
    const title = String(req.body.title ?? "").trim();
    const body = String(req.body.body ?? "").trim();
    if (!title) {
      res.status(400).render("index.njk", { memos: [...memos].reverse(), saved: false, error: t("spec.message.m002") });
      return;
    }
    if (!body) {
      res.status(400).render("index.njk", { memos: [...memos].reverse(), saved: false, error: t("spec.message.m003") });
      return;
    }
    memos.push({ id: nextId, title, body, createdAt: new Date().toISOString() });
    nextId += 1;
    res.redirect("/?saved=1");
  });
  return app;
}

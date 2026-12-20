import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Memo = { id: number; title: string; body: string; createdAt: string; updatedAt: string };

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

  function findMemo(id: number): Memo | undefined {
    return memos.find((memo) => memo.id === id);
  }

  function validate(title: string, body: string): string | null {
    if (!title) return t("spec.message.m001");
    if (title.length > 60) return t("spec.message.m002");
    if (!body) return t("spec.message.m003");
    if (body.length > 5000) return t("spec.message.m004");
    return null;
  }

  app.get("/", (req, res) => {
    const query = String(req.query.q ?? "").trim();
    const updated = req.query.updated === "1";
    const rows = memos
      .filter((memo) => memo.title.toLowerCase().includes(query.toLowerCase()))
      .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
    res.render("index.njk", { memos: rows, query, updated });
  });
  app.get("/memos/new", (_req, res) => {
    res.render("form.njk", { memo: null, action: "/memos/new", error: null });
  });
  app.post("/memos/new", (req, res) => {
    const title = String(req.body.title ?? "").trim();
    const body = String(req.body.body ?? "").trim();
    const error = validate(title, body);
    if (error) {
      res.status(400).render("form.njk", { memo: null, action: "/memos/new", error });
      return;
    }
    const now = new Date().toISOString();
    memos.push({ id: nextId, title, body, createdAt: now, updatedAt: now });
    nextId += 1;
    res.redirect("/?updated=1");
  });
  app.get("/memos/:id", (req, res) => {
    const memo = findMemo(Number(req.params.id));
    if (!memo) {
      res.status(404).send(t("spec.message.m006"));
      return;
    }
    res.render("detail.njk", { memo });
  });
  app.get("/memos/:id/edit", (req, res) => {
    const memo = findMemo(Number(req.params.id));
    if (!memo) {
      res.status(404).send(t("spec.message.m006"));
      return;
    }
    res.render("form.njk", { memo, action: `/memos/${memo.id}/edit`, error: null });
  });
  app.post("/memos/:id/edit", (req, res) => {
    const memo = findMemo(Number(req.params.id));
    if (!memo) {
      res.status(404).send(t("spec.message.m006"));
      return;
    }
    const title = String(req.body.title ?? "").trim();
    const body = String(req.body.body ?? "").trim();
    const error = validate(title, body);
    if (error) {
      res.status(400).render("form.njk", { memo, action: `/memos/${memo.id}/edit`, error });
      return;
    }
    memo.title = title;
    memo.body = body;
    memo.updatedAt = new Date().toISOString();
    res.redirect("/?updated=1");
  });
  return app;
}

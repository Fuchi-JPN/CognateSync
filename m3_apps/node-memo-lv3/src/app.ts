import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Memo = {
  id: number;
  title: string;
  body: string;
  status: string;
  tags: string[];
  createdAt: string;
  updatedAt: string;
};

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

  function parseTags(value: string): string[] {
    return value.split(",").map((tag) => tag.trim()).filter((tag) => tag.length > 0);
  }

  app.get("/", (req, res) => {
    const tag = String(req.query.tag ?? "").trim();
    const rows = memos
      .filter((memo) => memo.status === "published" && (!tag || memo.tags.includes(tag)))
      .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
    res.render("index.njk", { memos: rows, tag, count_text: t("spec.message.m001", { count: rows.length }) });
  });
  app.get("/memos/new", (_req, res) => {
    res.render("form.njk", { memo: null, action: "/memos/new", error: null });
  });
  app.post("/memos/new", (req, res) => {
    const title = String(req.body.title ?? "").trim();
    const body = String(req.body.body ?? "").trim();
    if (!title) {
      res.status(400).render("form.njk", { memo: null, action: "/memos/new", error: t("spec.message.m002") });
      return;
    }
    const now = new Date().toISOString();
    memos.push({
      id: nextId,
      title,
      body,
      status: "draft",
      tags: parseTags(String(req.body.tags ?? "")),
      createdAt: now,
      updatedAt: now,
    });
    nextId += 1;
    res.redirect("/");
  });
  app.get("/memos/:id", (req, res) => {
    const memo = findMemo(Number(req.params.id));
    if (!memo) {
      res.status(404).send(t("spec.message.m005"));
      return;
    }
    res.render("detail.njk", { memo, notice: null, error: null });
  });
  app.get("/memos/:id/edit", (req, res) => {
    const memo = findMemo(Number(req.params.id));
    if (!memo) {
      res.status(404).send(t("spec.message.m005"));
      return;
    }
    res.render("form.njk", { memo, action: `/memos/${memo.id}/edit`, error: null });
  });
  app.post("/memos/:id/edit", (req, res) => {
    const memo = findMemo(Number(req.params.id));
    if (!memo) {
      res.status(404).send(t("spec.message.m005"));
      return;
    }
    const title = String(req.body.title ?? "").trim();
    const body = String(req.body.body ?? "").trim();
    if (!title) {
      res.status(400).render("form.njk", { memo, action: `/memos/${memo.id}/edit`, error: t("spec.message.m002") });
      return;
    }
    memo.title = title;
    memo.body = body;
    memo.tags = parseTags(String(req.body.tags ?? ""));
    memo.updatedAt = new Date().toISOString();
    res.redirect(`/memos/${memo.id}`);
  });
  app.post("/memos/:id/publish", (req, res) => {
    const memo = findMemo(Number(req.params.id));
    if (!memo) {
      res.status(404).send(t("spec.message.m005"));
      return;
    }
    memo.status = "published";
    res.render("detail.njk", { memo, notice: t("spec.message.m003"), error: null });
  });
  app.post("/memos/:id/unpublish", (req, res) => {
    const memo = findMemo(Number(req.params.id));
    if (!memo) {
      res.status(404).send(t("spec.message.m005"));
      return;
    }
    memo.status = "draft";
    res.render("detail.njk", { memo, notice: t("spec.message.m004"), error: null });
  });
  return app;
}

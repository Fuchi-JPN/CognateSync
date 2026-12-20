import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Thread = { id: number; title: string; createdAt: string };
type Reply = { id: number; threadId: number; name: string; message: string; createdAt: string };

export function createApp(): express.Express {
  const app = express();
  const env = nunjucks.configure(path.join(process.cwd(), "src", "templates"), {
    autoescape: true,
    express: app,
  });
  env.addGlobal("t", t);
  app.use(express.urlencoded({ extended: false }));
  const threads: Thread[] = [];
  const replies: Reply[] = [];
  let nextThreadId = 1;
  let nextReplyId = 1;

  function findThread(id: number): Thread | undefined {
    return threads.find((thread) => thread.id === id);
  }

  app.get("/", (req, res) => {
    const created = req.query.created === "1";
    res.render("index.njk", { threads: [...threads].reverse(), created });
  });
  app.get("/threads/new", (_req, res) => {
    res.render("thread_new.njk", { error: null });
  });
  app.post("/threads/new", (req, res) => {
    const title = String(req.body.title ?? "").trim();
    if (!title) {
      res.status(400).render("thread_new.njk", { error: t("spec.message.m001") });
      return;
    }
    if (title.length > 80) {
      res.status(400).render("thread_new.njk", { error: t("spec.message.m002") });
      return;
    }
    threads.push({ id: nextThreadId, title, createdAt: new Date().toISOString() });
    nextThreadId += 1;
    res.redirect("/?created=1");
  });
  app.get("/threads/:id", (req, res) => {
    const thread = findThread(Number(req.params.id));
    if (!thread) {
      res.status(404).send(t("message.not_found"));
      return;
    }
    const posted = req.query.posted === "1";
    const threadReplies = replies.filter((reply) => reply.threadId === thread.id);
    res.render("thread.njk", { thread, replies: threadReplies, posted, error: null });
  });
  app.post("/threads/:id/replies", (req, res) => {
    const thread = findThread(Number(req.params.id));
    if (!thread) {
      res.status(404).send(t("message.not_found"));
      return;
    }
    const name = String(req.body.name ?? "").trim();
    const message = String(req.body.message ?? "").trim();
    const threadReplies = replies.filter((reply) => reply.threadId === thread.id);
    if (!name) {
      res.status(400).render("thread.njk", {
        thread,
        replies: threadReplies,
        posted: false,
        error: t("spec.message.m003"),
      });
      return;
    }
    if (!message) {
      res.status(400).render("thread.njk", {
        thread,
        replies: threadReplies,
        posted: false,
        error: t("spec.message.m004"),
      });
      return;
    }
    replies.push({
      id: nextReplyId,
      threadId: thread.id,
      name,
      message,
      createdAt: new Date().toISOString(),
    });
    nextReplyId += 1;
    res.redirect(`/threads/${thread.id}?posted=1`);
  });
  return app;
}

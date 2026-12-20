import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Thread = { id: number; title: string; status: string; createdAt: string };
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

  function threadReplies(id: number): Reply[] {
    return replies.filter((reply) => reply.threadId === id);
  }

  function renderThread(res: express.Response, thread: Thread, notice: string | null, error: string | null, status = 200): void {
    const items = threadReplies(thread.id);
    const countText = t("spec.message.m001", { count: items.length });
    res.status(status).render("thread.njk", { thread, replies: items, count_text: countText, notice, error });
  }

  app.get("/", (_req, res) => {
    const rows = [...threads].reverse().map((thread) => ({
      id: thread.id,
      title: thread.title,
      status: thread.status,
      reply_count: threadReplies(thread.id).length,
    }));
    res.render("index.njk", { threads: rows });
  });
  app.get("/threads/new", (_req, res) => {
    res.render("thread_new.njk", { error: null });
  });
  app.post("/threads/new", (req, res) => {
    const title = String(req.body.title ?? "").trim();
    if (!title) {
      res.status(400).render("thread_new.njk", { error: t("message.title_required") });
      return;
    }
    threads.push({ id: nextThreadId, title, status: "open", createdAt: new Date().toISOString() });
    nextThreadId += 1;
    res.redirect("/");
  });
  app.get("/threads/:id", (req, res) => {
    const thread = findThread(Number(req.params.id));
    if (!thread) {
      res.status(404).send(t("spec.message.m004"));
      return;
    }
    renderThread(res, thread, null, null);
  });
  app.post("/threads/:id/replies", (req, res) => {
    const thread = findThread(Number(req.params.id));
    if (!thread) {
      res.status(404).send(t("spec.message.m004"));
      return;
    }
    if (thread.status !== "open") {
      renderThread(res, thread, null, t("spec.message.m002"), 400);
      return;
    }
    const name = String(req.body.name ?? "").trim();
    const message = String(req.body.message ?? "").trim();
    if (!message) {
      renderThread(res, thread, null, t("spec.message.m003"), 400);
      return;
    }
    replies.push({ id: nextReplyId, threadId: thread.id, name: name || "anonymous", message, createdAt: new Date().toISOString() });
    nextReplyId += 1;
    res.redirect(`/threads/${thread.id}`);
  });
  app.post("/threads/:id/close", (req, res) => {
    const thread = findThread(Number(req.params.id));
    if (!thread) {
      res.status(404).send(t("spec.message.m004"));
      return;
    }
    thread.status = "closed";
    renderThread(res, thread, t("spec.message.m005"), null);
  });
  app.post("/threads/:id/reopen", (req, res) => {
    const thread = findThread(Number(req.params.id));
    if (!thread) {
      res.status(404).send(t("spec.message.m004"));
      return;
    }
    thread.status = "open";
    renderThread(res, thread, t("spec.message.m006"), null);
  });
  return app;
}

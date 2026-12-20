import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Task = { id: number; title: string; done: boolean };

export function createApp(): express.Express {
  const app = express();
  const env = nunjucks.configure(path.join(process.cwd(), "src", "templates"), {
    autoescape: true,
    express: app,
  });
  env.addGlobal("t", t);
  app.use(express.urlencoded({ extended: false }));
  const tasks: Task[] = [];
  let nextId = 1;

  app.get("/", (_req, res) => {
    res.render("index.njk", { tasks, error: null });
  });
  app.post("/tasks", (req, res) => {
    const title = String(req.body.title ?? "").trim();
    if (!title || title.length > 100) {
      res.status(400).render("index.njk", { tasks, error: t("spec.message.m002") });
      return;
    }
    tasks.push({ id: nextId, title, done: false });
    nextId += 1;
    res.redirect("/");
  });
  app.post("/tasks/:id/toggle", (req, res) => {
    const task = tasks.find((item) => item.id === Number(req.params.id));
    if (task) {
      task.done = !task.done;
    }
    res.redirect("/");
  });
  app.post("/tasks/:id/delete", (req, res) => {
    const index = tasks.findIndex((item) => item.id === Number(req.params.id));
    if (index >= 0) {
      tasks.splice(index, 1);
    }
    res.redirect("/");
  });
  return app;
}

import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Task = {
  id: number;
  title: string;
  priority: string;
  dueDate: string;
  done: boolean;
  createdAt: string;
};

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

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

  function validate(title: string, dueDate: string): string | null {
    if (!title) return t("spec.message.m001");
    if (title.length > 100) return t("spec.message.m002");
    if (!dueDate || !/^\d{4}-\d{2}-\d{2}$/.test(dueDate)) return t("spec.message.m003");
    if (dueDate < today()) return t("spec.message.m003");
    return null;
  }

  app.get("/", (req, res) => {
    const saved = req.query.saved === "1";
    const ordered = [...tasks].sort((a, b) => a.dueDate.localeCompare(b.dueDate));
    res.render("index.njk", { tasks: ordered, saved });
  });
  app.get("/tasks/new", (_req, res) => {
    res.render("form.njk", { task: null, action: "/tasks/new", error: null });
  });
  app.post("/tasks/new", (req, res) => {
    const title = String(req.body.title ?? "").trim();
    const dueDate = String(req.body.due_date ?? "").trim();
    const error = validate(title, dueDate);
    if (error) {
      res.status(400).render("form.njk", { task: null, action: "/tasks/new", error });
      return;
    }
    tasks.push({
      id: nextId,
      title,
      priority: String(req.body.priority ?? "medium"),
      dueDate,
      done: false,
      createdAt: new Date().toISOString(),
    });
    nextId += 1;
    res.redirect("/?saved=1");
  });
  app.get("/tasks/:id/edit", (req, res) => {
    const task = tasks.find((item) => item.id === Number(req.params.id));
    if (!task) {
      res.status(404).send(t("spec.message.m005"));
      return;
    }
    res.render("form.njk", { task, action: `/tasks/${task.id}/edit`, error: null });
  });
  app.post("/tasks/:id/edit", (req, res) => {
    const task = tasks.find((item) => item.id === Number(req.params.id));
    if (!task) {
      res.status(404).send(t("spec.message.m005"));
      return;
    }
    const title = String(req.body.title ?? "").trim();
    const dueDate = String(req.body.due_date ?? "").trim();
    const error = validate(title, dueDate);
    if (error) {
      res.status(400).render("form.njk", { task, action: `/tasks/${task.id}/edit`, error });
      return;
    }
    task.title = title;
    task.dueDate = dueDate;
    task.priority = String(req.body.priority ?? "medium");
    res.redirect("/?saved=1");
  });
  app.post("/tasks/:id/delete", (req, res) => {
    const index = tasks.findIndex((item) => item.id === Number(req.params.id));
    if (index >= 0) tasks.splice(index, 1);
    res.redirect("/");
  });
  return app;
}

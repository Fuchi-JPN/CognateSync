import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Task = {
  id: number;
  title: string;
  status: string;
  priority: string;
  dueDate: string;
  createdAt: string;
};

const NEXT_STATUS: Record<string, string> = {
  open: "in_progress",
  in_progress: "done",
  done: "archived",
};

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
  const notices: Record<string, string> = {
    in_progress: t("spec.message.m005"),
    done: t("spec.message.m006"),
    archived: t("spec.message.m007"),
  };

  function actions(): Array<{ target: string; label: string }> {
    return [
      { target: "in_progress", label: t("button.start") },
      { target: "done", label: t("button.complete") },
      { target: "archived", label: t("button.archive") },
    ];
  }

  app.get("/", (req, res) => {
    const statusFilter = String(req.query.status ?? "all");
    const shown = statusFilter === "all" ? tasks : tasks.filter((task) => task.status === statusFilter);
    const countText = t("spec.message.m001", { count: shown.length });
    res.render("index.njk", { tasks: shown, filter: statusFilter, count_text: countText, error: null });
  });
  app.post("/tasks", (req, res) => {
    const title = String(req.body.title ?? "").trim();
    if (!title) {
      const countText = t("spec.message.m001", { count: tasks.length });
      res.status(400).render("index.njk", {
        tasks,
        filter: "all",
        count_text: countText,
        error: t("spec.message.m002"),
      });
      return;
    }
    tasks.push({
      id: nextId,
      title,
      status: "open",
      priority: String(req.body.priority ?? "medium"),
      dueDate: String(req.body.due_date ?? ""),
      createdAt: new Date().toISOString(),
    });
    nextId += 1;
    res.redirect("/");
  });
  app.get("/tasks/:id", (req, res) => {
    const task = tasks.find((item) => item.id === Number(req.params.id));
    if (!task) {
      res.status(404).send(t("spec.message.m004"));
      return;
    }
    res.render("detail.njk", { task, actions: actions(), notice: null, error: null });
  });
  app.post("/tasks/:id/status", (req, res) => {
    const task = tasks.find((item) => item.id === Number(req.params.id));
    if (!task) {
      res.status(404).send(t("spec.message.m004"));
      return;
    }
    const newStatus = String(req.body.new_status ?? "");
    if (NEXT_STATUS[task.status] !== newStatus) {
      res.status(400).render("detail.njk", {
        task,
        actions: actions(),
        notice: null,
        error: t("spec.message.m003"),
      });
      return;
    }
    task.status = newStatus;
    res.render("detail.njk", {
      task,
      actions: actions(),
      notice: notices[newStatus],
      error: null,
    });
  });
  return app;
}

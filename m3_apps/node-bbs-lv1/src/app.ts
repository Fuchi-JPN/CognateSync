import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Post = { id: number; name: string; message: string; createdAt: string };

export function createApp(): express.Express {
  const app = express();
  const env = nunjucks.configure(path.join(process.cwd(), "src", "templates"), {
    autoescape: true,
    express: app,
  });
  env.addGlobal("t", t);
  app.use(express.urlencoded({ extended: false }));
  const posts: Post[] = [];
  let nextId = 1;

  app.get("/", (req, res) => {
    const posted = req.query.posted === "1";
    res.render("index.njk", { posts: [...posts].reverse(), posted, error: null });
  });
  app.post("/posts", (req, res) => {
    const name = String(req.body.name ?? "").trim();
    const message = String(req.body.message ?? "").trim();
    if (!name) {
      res.status(400).render("index.njk", {
        posts: [...posts].reverse(),
        posted: false,
        error: t("spec.message.m003"),
      });
      return;
    }
    if (!message) {
      res.status(400).render("index.njk", {
        posts: [...posts].reverse(),
        posted: false,
        error: t("spec.message.m004"),
      });
      return;
    }
    posts.push({ id: nextId, name, message, createdAt: new Date().toISOString() });
    nextId += 1;
    res.redirect("/?posted=1");
  });
  return app;
}

import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Item = { id: number; name: string; stock: number };

export function createApp(): express.Express {
  const app = express();
  const env = nunjucks.configure(path.join(process.cwd(), "src", "templates"), {
    autoescape: true,
    express: app,
  });
  env.addGlobal("t", t);
  app.use(express.urlencoded({ extended: false }));
  const items: Item[] = [];
  let nextId = 1;

  app.get("/", (req, res) => {
    const saved = req.query.saved === "1";
    res.render("index.njk", { items, saved, error: null });
  });
  app.post("/items", (req, res) => {
    const name = String(req.body.name ?? "").trim();
    const stockText = String(req.body.stock ?? "").trim();
    if (!name) {
      res.status(400).render("index.njk", { items, saved: false, error: t("spec.message.m002") });
      return;
    }
    const stock = Number(stockText);
    if (stockText === "" || !Number.isInteger(stock) || stock < 0) {
      res.status(400).render("index.njk", { items, saved: false, error: t("spec.message.m003") });
      return;
    }
    items.push({ id: nextId, name, stock });
    nextId += 1;
    res.redirect("/?saved=1");
  });
  app.post("/items/:id/delete", (req, res) => {
    const index = items.findIndex((item) => item.id === Number(req.params.id));
    if (index >= 0) items.splice(index, 1);
    res.redirect("/");
  });
  return app;
}

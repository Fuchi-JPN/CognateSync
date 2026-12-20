import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Item = { id: number; name: string; stock: number; threshold: number };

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

  function findItem(id: number): Item | undefined {
    return items.find((item) => item.id === id);
  }

  function validate(name: string, stockText: string, thresholdText: string): string | null {
    if (!name) return t("spec.message.m001");
    if (name.length > 50) return t("spec.message.m002");
    const stock = Number(stockText);
    if (stockText === "" || !Number.isInteger(stock) || stock < 0) return t("spec.message.m003");
    const threshold = Number(thresholdText);
    if (thresholdText === "" || !Number.isInteger(threshold) || threshold < 0) return t("spec.message.m004");
    return null;
  }

  app.get("/", (req, res) => {
    const saved = req.query.saved === "1";
    const rows = items.map((item) => ({
      id: item.id,
      name: item.name,
      stock: item.stock,
      threshold: item.threshold,
      warning: item.stock <= item.threshold,
    }));
    res.render("index.njk", { items: rows, saved, warning_text: t("spec.message.m005") });
  });
  app.get("/items/new", (_req, res) => {
    res.render("form.njk", { item: null, action: "/items/new", error: null });
  });
  app.post("/items/new", (req, res) => {
    const name = String(req.body.name ?? "").trim();
    const stockText = String(req.body.stock ?? "").trim();
    const thresholdText = String(req.body.threshold ?? "").trim();
    const error = validate(name, stockText, thresholdText);
    if (error) {
      res.status(400).render("form.njk", { item: null, action: "/items/new", error });
      return;
    }
    items.push({ id: nextId, name, stock: Number(stockText), threshold: Number(thresholdText) });
    nextId += 1;
    res.redirect("/?saved=1");
  });
  app.get("/items/:id/edit", (req, res) => {
    const item = findItem(Number(req.params.id));
    if (!item) {
      res.status(404).send(t("message.not_found"));
      return;
    }
    res.render("form.njk", { item, action: `/items/${item.id}/edit`, error: null });
  });
  app.post("/items/:id/edit", (req, res) => {
    const item = findItem(Number(req.params.id));
    if (!item) {
      res.status(404).send(t("message.not_found"));
      return;
    }
    const name = String(req.body.name ?? "").trim();
    const stockText = String(req.body.stock ?? "").trim();
    const thresholdText = String(req.body.threshold ?? "").trim();
    const error = validate(name, stockText, thresholdText);
    if (error) {
      res.status(400).render("form.njk", { item, action: `/items/${item.id}/edit`, error });
      return;
    }
    item.name = name;
    item.stock = Number(stockText);
    item.threshold = Number(thresholdText);
    res.redirect("/?saved=1");
  });
  app.post("/items/:id/delete", (req, res) => {
    const index = items.findIndex((item) => item.id === Number(req.params.id));
    if (index >= 0) items.splice(index, 1);
    res.redirect("/");
  });
  return app;
}

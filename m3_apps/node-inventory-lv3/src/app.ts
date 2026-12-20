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

  function renderDetail(res: express.Response, item: Item, notice: string | null, error: string | null, status = 200): void {
    res.status(status).render("detail.njk", { item, notice, error });
  }

  app.get("/", (_req, res) => {
    const countText = t("spec.message.m001", { count: items.length });
    res.render("index.njk", {
      items,
      count_text: countText,
      out_of_stock_text: t("spec.message.m002"),
      error: null,
    });
  });
  app.post("/items", (req, res) => {
    const name = String(req.body.name ?? "").trim();
    const stockText = String(req.body.stock ?? "").trim();
    const thresholdText = String(req.body.threshold ?? "").trim();
    const stock = Number(stockText);
    const threshold = Number(thresholdText);
    let error: string | null = null;
    if (!name) error = t("message.name_required");
    else if (stockText === "" || !Number.isInteger(stock) || stock < 0) error = t("message.stock_invalid");
    else if (thresholdText === "" || !Number.isInteger(threshold) || threshold < 0) error = t("message.threshold_invalid");
    if (error) {
      const countText = t("spec.message.m001", { count: items.length });
      res.status(400).render("index.njk", {
        items,
        count_text: countText,
        out_of_stock_text: t("spec.message.m002"),
        error,
      });
      return;
    }
    items.push({ id: nextId, name, stock, threshold });
    nextId += 1;
    res.redirect("/");
  });
  app.get("/items/:id", (req, res) => {
    const item = findItem(Number(req.params.id));
    if (!item) {
      res.status(404).send(t("spec.message.m005"));
      return;
    }
    renderDetail(res, item, null, null);
  });
  app.post("/items/:id/stock", (req, res) => {
    const item = findItem(Number(req.params.id));
    if (!item) {
      res.status(404).send(t("spec.message.m005"));
      return;
    }
    const quantityText = String(req.body.quantity ?? "").trim();
    const quantity = Number(quantityText);
    if (quantityText === "" || !Number.isInteger(quantity) || quantity < 1) {
      renderDetail(res, item, null, t("spec.message.m003"), 400);
      return;
    }
    const action = String(req.body.action ?? "");
    if (action === "in") {
      item.stock += quantity;
      renderDetail(res, item, t("spec.message.m006"), null);
      return;
    }
    if (item.stock < quantity) {
      renderDetail(res, item, null, t("spec.message.m004"), 400);
      return;
    }
    item.stock -= quantity;
    renderDetail(res, item, t("spec.message.m007"), null);
  });
  return app;
}

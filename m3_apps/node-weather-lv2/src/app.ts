import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Weather = { city: string; condition: string; temperature: number; humidity: number };
type HistoryEntry = { id: number; city: string; searchedAt: string };

const WEATHER: Record<string, Weather> = {
  Tokyo: { city: "Tokyo", condition: "Sunny", temperature: 22, humidity: 50 },
  Osaka: { city: "Osaka", condition: "Cloudy", temperature: 24, humidity: 60 },
  Sapporo: { city: "Sapporo", condition: "Rainy", temperature: 15, humidity: 80 },
};

export function createApp(): express.Express {
  const app = express();
  const env = nunjucks.configure(path.join(process.cwd(), "src", "templates"), {
    autoescape: true,
    express: app,
  });
  env.addGlobal("t", t);
  app.use(express.urlencoded({ extended: false }));
  const history: HistoryEntry[] = [];
  let nextId = 1;

  app.get("/", (_req, res) => {
    res.render("index.njk", { error: null });
  });
  app.post("/search", (req, res) => {
    const city = String(req.body.city ?? "").trim();
    if (!city) {
      res.status(400).render("index.njk", { error: t("spec.message.m001") });
      return;
    }
    if (city.length > 30) {
      res.status(400).render("index.njk", { error: t("spec.message.m002") });
      return;
    }
    if (!WEATHER[city]) {
      res.status(404).render("index.njk", { error: t("spec.message.m003") });
      return;
    }
    history.push({ id: nextId, city, searchedAt: new Date().toISOString() });
    nextId += 1;
    res.redirect(`/weather/${city}`);
  });
  app.get("/weather/:city", (req, res) => {
    const weather = WEATHER[String(req.params.city)];
    if (!weather) {
      res.status(404).send(t("spec.message.m003"));
      return;
    }
    res.render("weather.njk", { weather });
  });
  app.get("/history", (req, res) => {
    const deleted = req.query.deleted === "1";
    res.render("history.njk", { history: [...history].reverse(), deleted });
  });
  app.post("/history/:id/delete", (req, res) => {
    const index = history.findIndex((entry) => entry.id === Number(req.params.id));
    if (index >= 0) history.splice(index, 1);
    res.redirect("/history?deleted=1");
  });
  return app;
}

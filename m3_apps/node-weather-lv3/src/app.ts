import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Weather = { city: string; condition: string; temperature: number; humidity: number };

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
  const favorites: string[] = [];

  function renderIndex(res: express.Response, error: string | null, status = 200): void {
    const countText = t("spec.message.m001", { count: favorites.length });
    res.status(status).render("index.njk", {
      favorites,
      count_text: countText,
      empty_text: t("spec.message.m002"),
      error,
    });
  }

  app.get("/", (_req, res) => {
    renderIndex(res, null);
  });
  app.post("/search", (req, res) => {
    const city = String(req.body.city ?? "").trim();
    if (!city) {
      renderIndex(res, t("spec.message.m003"), 400);
      return;
    }
    if (!WEATHER[city]) {
      renderIndex(res, t("spec.message.m004"), 404);
      return;
    }
    res.redirect(`/weather/${city}`);
  });
  app.get("/weather/:city", (req, res) => {
    const city = String(req.params.city);
    const weather = WEATHER[city];
    if (!weather) {
      res.status(404).send(t("spec.message.m004"));
      return;
    }
    const notice = req.query.added === "1" ? t("spec.message.m005") : req.query.removed === "1" ? t("spec.message.m006") : null;
    res.render("weather.njk", { weather, favorite: favorites.includes(city), notice });
  });
  app.post("/weather/:city/favorite", (req, res) => {
    const city = String(req.params.city);
    if (!WEATHER[city]) {
      res.status(404).send(t("spec.message.m004"));
      return;
    }
    if (!favorites.includes(city)) favorites.push(city);
    res.redirect(`/weather/${city}?added=1`);
  });
  app.post("/weather/:city/unfavorite", (req, res) => {
    const city = String(req.params.city);
    if (!WEATHER[city]) {
      res.status(404).send(t("spec.message.m004"));
      return;
    }
    const index = favorites.indexOf(city);
    if (index >= 0) favorites.splice(index, 1);
    res.redirect(`/weather/${city}?removed=1`);
  });
  app.get("/favorites", (_req, res) => {
    const countText = t("spec.message.m001", { count: favorites.length });
    res.render("favorites.njk", {
      favorites,
      count_text: countText,
      empty_text: t("spec.message.m002"),
    });
  });
  return app;
}

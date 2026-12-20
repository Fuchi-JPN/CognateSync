import path from "node:path";
import express from "express";
import nunjucks from "nunjucks";
import { t } from "./i18n";

type Weather = { city: string; condition: string; temperature: number };

const WEATHER: Record<string, Weather> = {
  Tokyo: { city: "Tokyo", condition: "Sunny", temperature: 22 },
  Osaka: { city: "Osaka", condition: "Cloudy", temperature: 24 },
  Sapporo: { city: "Sapporo", condition: "Rainy", temperature: 15 },
};

export function createApp(): express.Express {
  const app = express();
  const env = nunjucks.configure(path.join(process.cwd(), "src", "templates"), {
    autoescape: true,
    express: app,
  });
  env.addGlobal("t", t);
  app.use(express.urlencoded({ extended: false }));
  app.get("/", (_req, res) => {
    res.render("index.njk", { weather: null, notice: null, error: null });
  });
  app.post("/weather", (req, res) => {
    const city = String(req.body.city ?? "").trim();
    if (!city) {
      res.status(400).render("index.njk", { weather: null, notice: null, error: t("spec.message.m001") });
      return;
    }
    const weather = WEATHER[city];
    if (!weather) {
      res.status(404).render("index.njk", { weather: null, notice: null, error: t("spec.message.m002") });
      return;
    }
    res.render("index.njk", { weather, notice: t("spec.message.m003"), error: null });
  });
  return app;
}

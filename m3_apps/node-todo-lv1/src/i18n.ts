import fs from "node:fs";
import path from "node:path";

const catalogs: Record<string, Record<string, string>> = {};

function currentLanguage(): string {
  return process.env.COGNATESYNC_LANG ?? "en";
}

function loadCatalog(): Record<string, string> {
  const language = currentLanguage();
  if (!catalogs[language]) {
    const file = path.join(process.cwd(), "locales", `${language}.json`);
    const data = JSON.parse(fs.readFileSync(file, "utf-8")) as {
      messages: Array<{ key: string; text: string }>;
    };
    const map: Record<string, string> = {};
    for (const item of data.messages) {
      map[item.key] = item.text;
    }
    catalogs[language] = map;
  }
  return catalogs[language];
}

export function t(key: string, params: Record<string, string | number> = {}): string {
  const text = loadCatalog()[key];
  return text.replace(/\{(\w+)\}/g, (_match, name: string) =>
    name in params ? String(params[name]) : `{${name}}`,
  );
}

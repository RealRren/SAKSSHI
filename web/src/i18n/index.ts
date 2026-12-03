import en from "./en.json";
import si from "./si.json";
import ta from "./ta.json";

export type Lang = "en" | "si" | "ta";

const DICTIONARIES: Record<Lang, Record<string, string>> = {
  en: en as Record<string, string>,
  si: si as Record<string, string>,
  ta: ta as Record<string, string>,
};

export const LANGUAGES: Lang[] = ["en", "si", "ta"];

const LANGUAGE_KEY = "saakshi.language";

export function getStoredLanguage(): Lang {
  const stored = localStorage.getItem(LANGUAGE_KEY);
  return stored === "si" || stored === "ta" ? stored : "en";
}

export function storeLanguage(lang: Lang): void {
  localStorage.setItem(LANGUAGE_KEY, lang);
}

export function hasTranslation(lang: Lang, key: string): boolean {
  return Boolean(DICTIONARIES[lang]?.[key]);
}

export function translate(lang: Lang, key: string, vars?: Record<string, string | number>): string {
  const template = DICTIONARIES[lang]?.[key] ?? DICTIONARIES.en[key] ?? key;
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in vars ? String(vars[name]) : match,
  );
}

/** Human-readable fallback for a code the dictionaries do not know. */
export function humanize(code: string): string {
  return code
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

/** Label for a ruleset code: translated when available, otherwise readable. */
export function label(lang: Lang, prefix: string, code: string): string {
  const key = `${prefix}.${code}`;
  return hasTranslation(lang, key) ? translate(lang, key) : humanize(code);
}

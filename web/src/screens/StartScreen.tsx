import { useState } from "react";

import { storeReviewer } from "../api";
import { type Lang, storeLanguage, translate } from "../i18n";

type Props = {
  lang: Lang;
  onLanguage: (lang: Lang) => void;
  onStart: (reviewer: string) => void;
};

export function StartScreen({ lang, onLanguage, onStart }: Props) {
  const [name, setName] = useState("");
  const t = (key: string) => translate(lang, key);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    storeReviewer(trimmed);
    onStart(trimmed);
  }

  return (
    <main className="screen start">
      <h1>{t("start.title")}</h1>
      <form onSubmit={submit} className="stack">
        <label className="field">
          <span>{t("start.reviewer")}</span>
          <input
            name="reviewer"
            value={name}
            onChange={(event) => setName(event.target.value)}
            autoComplete="name"
            required
          />
        </label>
        <p className="hint">{t("start.reviewer_hint")}</p>
        <fieldset className="field">
          <legend>{t("start.language")}</legend>
          <div className="segmented">
            {(["en", "si"] as Lang[]).map((option) => (
              <button
                type="button"
                key={option}
                className={option === lang ? "active" : ""}
                aria-pressed={option === lang}
                onClick={() => {
                  storeLanguage(option);
                  onLanguage(option);
                }}
              >
                {t(`lang.${option}`)}
              </button>
            ))}
          </div>
        </fieldset>
        <button type="submit" className="primary" disabled={!name.trim()}>
          {t("action.continue")}
        </button>
      </form>
    </main>
  );
}

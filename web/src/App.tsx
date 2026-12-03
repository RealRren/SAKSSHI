import { useCallback, useEffect, useState } from "react";

import { api, clearReviewer, getStoredReviewer } from "./api";
import { getStoredLanguage, type Lang, storeLanguage, translate } from "./i18n";
import { AssessmentScreen } from "./screens/AssessmentScreen";
import { CaptureScreen } from "./screens/CaptureScreen";
import { DashboardScreen } from "./screens/DashboardScreen";
import { ResultScreen } from "./screens/ResultScreen";
import { ReviewScreen } from "./screens/ReviewScreen";
import { StartScreen } from "./screens/StartScreen";
import type { Ruleset } from "./types";

type Screen = "start" | "dashboard" | "capture" | "review" | "assessment" | "result";
type Route = { screen: Screen; id?: string };

const SCREENS: Screen[] = ["capture", "review", "assessment", "result"];

function parseRoute(hash: string): Route {
  const path = hash.replace(/^#\/?/, "");
  const [screen, id] = path.split("/");
  if (SCREENS.includes(screen as Screen) && id) {
    return { screen: screen as Screen, id };
  }
  return { screen: "dashboard" };
}

export function App() {
  const [reviewer, setReviewer] = useState(getStoredReviewer());
  const [lang, setLang] = useState<Lang>(getStoredLanguage());
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.hash));
  const [ruleset, setRuleset] = useState<Ruleset | null>(null);
  const [fakeLlm, setFakeLlm] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    function onHashChange() {
      setRoute(parseRoute(window.location.hash));
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    api
      .ruleset()
      .then(setRuleset)
      .catch((caught) =>
        setError(caught instanceof Error ? caught.message : translate(lang, "common.error")),
      );
    api
      .health()
      .then((health) => setFakeLlm(health.fake_llm))
      .catch(() => setFakeLlm(false));
  }, []);

  const navigate = useCallback((screen: Screen, id?: string) => {
    window.location.hash = id ? `#/${screen}/${id}` : `#/${screen}`;
  }, []);

  function changeLanguage(next: Lang) {
    storeLanguage(next);
    setLang(next);
  }

  if (!reviewer) {
    return (
      <StartScreen
        lang={lang}
        onLanguage={changeLanguage}
        onStart={(name) => {
          setReviewer(name);
          navigate("dashboard");
        }}
      />
    );
  }

  const t = (key: string) => translate(lang, key);

  return (
    <div className="app">
      <header className="topbar">
        <div>
          <strong>{t("app.title")}</strong>
          <span className="hint"> · {t("app.subtitle")}</span>
        </div>
        <div className="row">
          <span className="hint">{reviewer}</span>
          <button
            type="button"
            onClick={() => {
              clearReviewer();
              setReviewer("");
            }}
          >
            {t("nav.change_reviewer")}
          </button>
        </div>
      </header>

      {fakeLlm ? (
        <div className="banner" role="alert">
          {t("test_mode.banner")}
        </div>
      ) : null}

      <nav className="crumbs">
        <button type="button" onClick={() => navigate("dashboard")}>
          {t("dashboard.title")}
        </button>
        {route.screen !== "dashboard" ? (
          <button type="button" onClick={() => navigate("dashboard")}>
            ← {t("action.back")}
          </button>
        ) : null}
      </nav>

      {error ? <p className="error">{error}</p> : null}

      {route.screen === "dashboard" && ruleset ? (
        <DashboardScreen
          lang={lang}
          ruleset={ruleset}
          onOpen={(id, screen) => navigate(screen, id)}
        />
      ) : null}

      {route.screen !== "dashboard" && !ruleset && !error ? (
        <main className="screen">
          <p className="hint">{t("common.loading")}</p>
        </main>
      ) : null}

      {ruleset && route.screen === "capture" && route.id ? (
        <CaptureScreen
          inspectionId={route.id}
          lang={lang}
          ruleset={ruleset}
          onReview={() => navigate("review", route.id)}
        />
      ) : null}

      {ruleset && route.screen === "review" && route.id ? (
        <ReviewScreen
          inspectionId={route.id}
          lang={lang}
          ruleset={ruleset}
          onAssessment={() => navigate("assessment", route.id)}
        />
      ) : null}

      {ruleset && route.screen === "assessment" && route.id ? (
        <AssessmentScreen
          inspectionId={route.id}
          lang={lang}
          ruleset={ruleset}
          onResult={() => navigate("result", route.id)}
        />
      ) : null}

      {route.screen === "result" && route.id ? (
        <ResultScreen inspectionId={route.id} lang={lang} />
      ) : null}
    </div>
  );
}

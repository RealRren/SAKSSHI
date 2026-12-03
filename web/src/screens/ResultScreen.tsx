import { useEffect, useState } from "react";

import { api } from "../api";
import { type Lang, label, translate } from "../i18n";
import type { Detail } from "../types";

type Props = {
  inspectionId: string;
  lang: Lang;
};

export function ResultScreen({ inspectionId, lang }: Props) {
  const t = (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    api
      .getInspection(inspectionId)
      .then((fresh) => {
        if (!cancelled) setDetail(fresh);
      })
      .catch((caught) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : t("common.error"));
      });
    return () => {
      cancelled = true;
    };
  }, [inspectionId]);

  if (error) {
    return (
      <main className="screen">
        <h1>{t("result.title")}</h1>
        <p className="error">{error}</p>
      </main>
    );
  }

  const assessment = detail?.latest_assessment;
  if (!detail) {
    return (
      <main className="screen">
        <h1>{t("result.title")}</h1>
        <p className="hint">{t("common.loading")}</p>
      </main>
    );
  }
  if (!assessment) {
    return (
      <main className="screen">
        <h1>{t("result.title")}</h1>
        <p className="hint">{t("result.none")}</p>
      </main>
    );
  }

  const result = assessment.result;

  return (
    <main className="screen">
      <h1>{t("result.title")}</h1>
      <p className="hint">
        {detail.inspection.household_ref} ·{" "}
        {t("result.ruleset", {
          ruleset: result.ruleset_id,
          date: result.ruleset_effective_from,
        })}
      </p>

      <section className="card">
        <h2>{t("result.overall")}</h2>
        <p className={`statusline status-${result.status}`}>
          {t(`criterion_status.${result.status}`)}
        </p>
      </section>

      <section className="card referral">
        <h2>{t("result.referral")}</h2>
        <p>{result.referral}</p>
      </section>

      <section className="card">
        <h2>{t("result.table")}</h2>
        <table className="result-table">
          <thead>
            <tr>
              <th>{t("result.section")}</th>
              <th>{t("result.status")}</th>
              <th>{t("result.explanation")}</th>
            </tr>
          </thead>
          <tbody>
            {result.criteria.map((criterion) => (
              <tr key={criterion.id}>
                <td>{criterion.section}</td>
                <td>
                  <span className={`chip status-${criterion.status}`}>
                    {t(`criterion_status.${criterion.status}`)}
                  </span>
                  {criterion.advisory ? (
                    <span className="hint advisory"> {t("result.advisory")}</span>
                  ) : null}
                </td>
                <td>
                  {criterion.explanation}
                  {criterion.advisory && criterion.advisory_note ? (
                    <span className="hint"> ({criterion.advisory_note})</span>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="hint">
          {result.weighted_damage.advisory
            ? `${label(lang, "field", "weighted_damage_percent")}: ${
                result.weighted_damage.percent ?? "—"
              } — ${result.weighted_damage.advisory_note}`
            : `${label(lang, "field", "weighted_damage_percent")}: ${
                result.weighted_damage.percent ?? "—"
              }`}
        </p>
      </section>

      <p className="hint footer-note">{t("result.footer")}</p>
    </main>
  );
}

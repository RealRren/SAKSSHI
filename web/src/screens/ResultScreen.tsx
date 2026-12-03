import { useEffect, useState } from "react";

import { api } from "../api";
import { type Lang, label, translate } from "../i18n";
import type { Detail, ReportVersion } from "../types";

type Props = {
  inspectionId: string;
  lang: Lang;
};

export function ResultScreen({ inspectionId, lang }: Props) {
  const t = (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [reports, setReports] = useState<ReportVersion[]>([]);
  const [reportLang, setReportLang] = useState<Lang>(lang);
  const [reportError, setReportError] = useState("");
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .getInspection(inspectionId)
      .then((fresh) => {
        if (cancelled) return;
        setDetail(fresh);
        setReportLang(
          fresh.inspection.language === "si" || fresh.inspection.language === "ta"
            ? fresh.inspection.language
            : "en",
        );
      })
      .catch((caught) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : t("common.error"));
      });
    return () => {
      cancelled = true;
    };
  }, [inspectionId]);

  useEffect(() => {
    let cancelled = false;
    api
      .listReports(inspectionId)
      .then((rows) => {
        if (!cancelled) setReports(rows);
      })
      .catch(() => {
        // The version list is optional until a report exists.
      });
    return () => {
      cancelled = true;
    };
  }, [inspectionId]);

  async function generateReport() {
    setGenerating(true);
    setReportError("");
    try {
      await api.createReport(inspectionId, reportLang);
      setReports(await api.listReports(inspectionId));
    } catch (caught) {
      setReportError(caught instanceof Error ? caught.message : t("common.error"));
    } finally {
      setGenerating(false);
    }
  }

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

      <section className="card" data-testid="report-section">
        <h2>{t("result.report_heading")}</h2>
        <p className="hint">{t("result.report_hint")}</p>
        <div className="row wrap">
          <label className="field report-language">
            <span>{t("result.report_language")}</span>
            <select
              value={reportLang}
              onChange={(event) => setReportLang(event.target.value as Lang)}
            >
              <option value="si">{t("lang.si")}</option>
              <option value="ta">{t("lang.ta")}</option>
              <option value="en">{t("lang.en")}</option>
            </select>
          </label>
          <button
            type="button"
            className="primary"
            disabled={generating}
            onClick={() => void generateReport()}
          >
            {generating ? t("result.report_generating") : t("result.report_generate")}
          </button>
        </div>
        {reportError ? <p className="error">{reportError}</p> : null}
        {reports.length === 0 ? (
          <p className="hint">{t("result.report_none")}</p>
        ) : (
          <ul className="list">
            {reports.map((version) => (
              <li key={version.id} className="row wrap report-row">
                <span className="hint">
                  {t("result.report_version", { version: version.version })} ·{" "}
                  {t(`lang.${version.lang}`)} · {version.created_at}
                </span>
                <a
                  className="button"
                  href={api.reportUrl(version.id)}
                  target="_blank"
                  rel="noreferrer"
                >
                  {t("result.report_open")}
                </a>
              </li>
            ))}
          </ul>
        )}
      </section>

      <p className="hint footer-note">{t("result.footer")}</p>
    </main>
  );
}

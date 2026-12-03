import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "../api";
import { type Lang, label, translate } from "../i18n";
import type { Inspection, Ruleset } from "../types";

const STATUSES = ["draft", "captured", "extracted", "in_review", "assessed"] as const;

type Props = {
  lang: Lang;
  ruleset: Ruleset;
  onOpen: (inspectionId: string, screen: "capture" | "review" | "assessment" | "result") => void;
};

export function DashboardScreen({ lang, ruleset, onOpen }: Props) {
  const t = (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars);
  const [inspections, setInspections] = useState<Inspection[]>([]);
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const buildingTypes = Object.keys(ruleset.weights);
  const [form, setForm] = useState<{
    household_ref: string;
    gn_division: string;
    building_type: string;
    language: string;
  }>({
    household_ref: "",
    gn_division: "",
    building_type: buildingTypes[0] ?? "",
    language: lang,
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setInspections(await api.listInspections(status || undefined));
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("common.error"));
    } finally {
      setLoading(false);
    }
  }, [status]);

  useEffect(() => {
    void load();
  }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setFormError("");
    try {
      await api.createInspection({ ...form, language: form.language });
      setForm((current) => ({ ...current, household_ref: "" }));
      await load();
    } catch (caught) {
      setFormError(
        caught instanceof ApiError ? caught.message : caught instanceof Error ? caught.message : t("common.error"),
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="screen">
      <h1>{t("dashboard.title")}</h1>

      <label className="field">
        <span>{t("dashboard.filter")}</span>
        <select value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">{t("dashboard.all")}</option>
          {STATUSES.map((value) => (
            <option key={value} value={value}>
              {t(`inspection_status.${value}`)}
            </option>
          ))}
        </select>
      </label>

      {error ? <p className="error">{error}</p> : null}
      {loading ? <p className="hint">{t("common.loading")}</p> : null}
      {!loading && inspections.length === 0 ? <p className="hint">{t("dashboard.empty")}</p> : null}

      <ul className="list">
        {inspections.map((inspection) => (
          <li key={inspection.id} className="card">
            <div className="card-head">
              <strong>{inspection.household_ref}</strong>
              <span className={`chip status-${inspection.status}`}>
                {t(`inspection_status.${inspection.status}`)}
              </span>
              {inspection.counts?.integrity_warnings ? (
                <span className="chip chip-warning" data-testid="integrity-warning-badge">
                  {t("dashboard.integrity_warnings", {
                    n: inspection.counts.integrity_warnings,
                  })}
                </span>
              ) : null}
            </div>
            <p className="hint">
              {inspection.gn_division} ·{" "}
              {label(lang, "building_type", inspection.building_type)} ·{" "}
              {inspection.id}
            </p>
            {inspection.counts ? (
              <p className="hint">{t("dashboard.counts", { ...inspection.counts })}</p>
            ) : null}
            <div className="row wrap">
              <button type="button" onClick={() => onOpen(inspection.id, "capture")}>
                {t("capture.title")}
              </button>
              <button type="button" onClick={() => onOpen(inspection.id, "review")}>
                {t("review.title")}
              </button>
              <button type="button" onClick={() => onOpen(inspection.id, "assessment")}>
                {t("assessment.title")}
              </button>
              <button type="button" onClick={() => onOpen(inspection.id, "result")}>
                {t("result.title")}
              </button>
            </div>
          </li>
        ))}
      </ul>

      <section className="card">
        <h2>{t("dashboard.new")}</h2>
        <form className="stack" onSubmit={create}>
          <label className="field">
            <span>{t("dashboard.household_ref")}</span>
            <input
              name="household_ref"
              value={form.household_ref}
              onChange={(event) => setForm({ ...form, household_ref: event.target.value })}
              required
            />
          </label>
          <p className="hint">{t("dashboard.household_ref_hint")}</p>
          <label className="field">
            <span>{t("dashboard.gn_division")}</span>
            <input
              name="gn_division"
              value={form.gn_division}
              onChange={(event) => setForm({ ...form, gn_division: event.target.value })}
              required
            />
          </label>
          <label className="field">
            <span>{t("dashboard.building_type")}</span>
            <select
              name="building_type"
              value={form.building_type}
              onChange={(event) => setForm({ ...form, building_type: event.target.value })}
            >
              {buildingTypes.map((value) => (
                <option key={value} value={value}>
                  {label(lang, "building_type", value)}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>{t("dashboard.language")}</span>
            <select
              name="language"
              value={form.language}
              onChange={(event) => setForm({ ...form, language: event.target.value })}
            >
              <option value="si">{t("lang.si")}</option>
              <option value="ta">{t("lang.ta")}</option>
              <option value="en">{t("lang.en")}</option>
            </select>
          </label>
          {formError ? (
            <p className="error" role="alert">
              {formError}
            </p>
          ) : null}
          <button type="submit" className="primary" disabled={saving}>
            {t("dashboard.create")}
          </button>
        </form>
      </section>
    </main>
  );
}

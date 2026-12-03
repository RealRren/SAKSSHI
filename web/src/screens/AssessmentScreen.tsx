import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { type Lang, label, translate } from "../i18n";
import type { AssessmentPayload, Detail, Ruleset } from "../types";

type Props = {
  inspectionId: string;
  lang: Lang;
  ruleset: Ruleset;
  onResult: () => void;
};

type BooleanChoice = "" | "yes" | "no";

type Values = {
  weights: Record<string, string>;
  measurements: Record<string, string>;
  notMeasured: Record<string, boolean>;
  booleans: Record<string, BooleanChoice>;
  materials: Record<string, string>;
};

const EMPTY: Values = { weights: {}, measurements: {}, notMeasured: {}, booleans: {}, materials: {} };

export function buildAssessmentPayload(
  ruleset: Ruleset,
  buildingType: string,
  values: Values,
): AssessmentPayload {
  const payload: AssessmentPayload = {
    building_type: buildingType,
    component_damage_percent: {},
  };
  for (const entry of ruleset.weights[buildingType] ?? []) {
    const raw = values.weights[entry.key];
    if (raw !== undefined && raw !== "") {
      payload.component_damage_percent[entry.key] = Number(raw);
    }
  }
  for (const field of ruleset.measurements) {
    const raw = values.measurements[field.input];
    payload[field.input] = values.notMeasured[field.input] || raw === undefined || raw === "" ? null : Number(raw);
  }
  for (const field of ruleset.booleans) {
    const choice = values.booleans[field.input] ?? "";
    payload[field.input] = choice === "yes" ? true : choice === "no" ? false : null;
  }
  for (const name of Object.keys(ruleset.materials)) {
    const choice = values.materials[name] ?? "";
    payload[name] = choice === "" ? null : choice;
  }
  return payload;
}

export function AssessmentScreen({ inspectionId, lang, ruleset, onResult }: Props) {
  const t = (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [values, setValues] = useState<Values>(EMPTY);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const initialised = useRef(false);

  useEffect(() => {
    let cancelled = false;
    api
      .getInspection(inspectionId)
      .then((fresh) => {
        if (cancelled) return;
        setDetail(fresh);
        if (initialised.current) return;
        initialised.current = true;
        const payload = fresh.assessment_input?.payload;
        const next: Values = { ...EMPTY, weights: {}, measurements: {}, notMeasured: {}, booleans: {}, materials: {} };
        for (const entry of ruleset.weights[fresh.inspection.building_type] ?? []) {
          const value = payload?.component_damage_percent?.[entry.key];
          next.weights[entry.key] = typeof value === "number" ? String(value) : "";
        }
        for (const field of ruleset.measurements) {
          const value = payload?.[field.input];
          next.measurements[field.input] = typeof value === "number" ? String(value) : "";
          next.notMeasured[field.input] = typeof value === "number" ? false : true;
        }
        for (const field of ruleset.booleans) {
          const value = payload?.[field.input];
          next.booleans[field.input] =
            value === true ? "yes" : value === false ? "no" : "";
        }
        for (const name of Object.keys(ruleset.materials)) {
          const value = payload?.[name];
          next.materials[name] = typeof value === "string" ? value : "";
        }
        setValues(next);
      })
      .catch((caught) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : t("common.error"));
      });
    return () => {
      cancelled = true;
    };
  }, [inspectionId, ruleset]);

  async function save(): Promise<AssessmentPayload | null> {
    if (!detail) return null;
    const payload = buildAssessmentPayload(ruleset, detail.inspection.building_type, values);
    setBusy(true);
    setError("");
    try {
      await api.saveAssessmentInput(inspectionId, payload);
      setStatus(t("assessment.saved"));
      return payload;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("common.error"));
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function run() {
    const payload = await save();
    if (!payload) return;
    setBusy(true);
    setStatus(t("assessment.running"));
    try {
      await api.assess(inspectionId);
      onResult();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  if (!detail) {
    return (
      <main className="screen">
        <h1>{t("assessment.title")}</h1>
        {error ? <p className="error">{error}</p> : <p className="hint">{t("common.loading")}</p>}
      </main>
    );
  }

  const buildingType = detail.inspection.building_type;
  const weights = ruleset.weights[buildingType] ?? [];

  return (
    <main className="screen">
      <h1>{t("assessment.title")}</h1>
      <p className="hint">
        {detail.inspection.household_ref} · {detail.inspection.id}
      </p>

      <label className="field">
        <span>{t("assessment.building_type")}</span>
        <input value={label(lang, "field", buildingType)} readOnly />
      </label>

      <section className="card">
        <h2>{t("assessment.weights")}</h2>
        {ruleset.weights_advisory ? (
          <p className="hint">{t("assessment.weights_advisory")}</p>
        ) : null}
        {weights.map((entry) => (
          <label className="field" key={entry.key}>
            <span>
              {label(lang, "field", entry.key)} ({entry.percent}%)
            </span>
            <input
              type="number"
              min={0}
              max={100}
              value={values.weights[entry.key] ?? ""}
              onChange={(event) =>
                setValues((current) => ({
                  ...current,
                  weights: { ...current.weights, [entry.key]: event.target.value },
                }))
              }
            />
          </label>
        ))}
      </section>

      <section className="card">
        <h2>{t("assessment.measurements")}</h2>
        {ruleset.measurements.map((field) => {
          const notMeasured = values.notMeasured[field.input] ?? true;
          return (
            <div className="field" key={field.input}>
              <span>
                {label(lang, "field", field.input)} · {field.section}
                {field.unit ? ` · ${t("assessment.unit", { unit: field.unit })}` : ""}
              </span>
              <input
                type="number"
                step="any"
                aria-label={label(lang, "field", field.input)}
                disabled={notMeasured}
                value={notMeasured ? "" : (values.measurements[field.input] ?? "")}
                onChange={(event) =>
                  setValues((current) => ({
                    ...current,
                    measurements: { ...current.measurements, [field.input]: event.target.value },
                  }))
                }
              />
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={notMeasured}
                  onChange={(event) =>
                    setValues((current) => ({
                      ...current,
                      notMeasured: { ...current.notMeasured, [field.input]: event.target.checked },
                    }))
                  }
                />
                <span>{t("assessment.not_measured")}</span>
              </label>
            </div>
          );
        })}
      </section>

      <section className="card">
        <h2>{t("assessment.flags")}</h2>
        {ruleset.booleans.map((field) => (
          <label className="field" key={field.input}>
            <span>
              {label(lang, "field", field.input)} · {field.section}
            </span>
            <select
              aria-label={label(lang, "field", field.input)}
              value={values.booleans[field.input] ?? ""}
              onChange={(event) =>
                setValues((current) => ({
                  ...current,
                  booleans: {
                    ...current.booleans,
                    [field.input]: event.target.value as BooleanChoice,
                  },
                }))
              }
            >
              <option value="">{t("assessment.unknown")}</option>
              <option value="yes">{t("assessment.yes")}</option>
              <option value="no">{t("assessment.no")}</option>
            </select>
          </label>
        ))}
      </section>

      <section className="card">
        <h2>{t("assessment.materials")}</h2>
        {Object.entries(ruleset.materials).map(([name, codes]) => (
          <label className="field" key={name}>
            <span>{label(lang, "field", name)}</span>
            <select
              aria-label={label(lang, "field", name)}
              value={values.materials[name] ?? ""}
              onChange={(event) =>
                setValues((current) => ({
                  ...current,
                  materials: { ...current.materials, [name]: event.target.value },
                }))
              }
            >
              <option value="">{t("assessment.not_assessed")}</option>
              {codes.map((code) => (
                <option key={code} value={code}>
                  {label(lang, "material", code)}
                </option>
              ))}
            </select>
          </label>
        ))}
      </section>

      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      {status ? <p className="hint">{status}</p> : null}

      <div className="row wrap">
        <button type="button" disabled={busy} onClick={() => void save()}>
          {t("assessment.save")}
        </button>
        <button type="button" className="primary" disabled={busy} onClick={() => void run()}>
          {t("assessment.run")}
        </button>
      </div>
    </main>
  );
}

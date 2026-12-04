import { Fragment, useCallback, useEffect, useMemo, useState } from "react";

import { api } from "../api";
import { FrameImage } from "../components/FrameImage";
import { IntegrityPanel } from "../components/IntegrityPanel";
import { Lightbox } from "../components/Lightbox";
import { type Lang, label, translate } from "../i18n";
import type { Detail, ObservationRow, Ruleset } from "../types";

type Props = {
  inspectionId: string;
  lang: Lang;
  ruleset: Ruleset;
  onAssessment: () => void;
};

export function ReviewScreen({ inspectionId, lang, ruleset, onAssessment }: Props) {
  const t = (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [component, setComponent] = useState("");
  const [viewed, setViewed] = useState<Set<string>>(new Set());
  const [openId, setOpenId] = useState<number | null>(null);
  const [lightbox, setLightbox] = useState<{ frames: string[]; index: number } | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editDescription, setEditDescription] = useState("");
  const [reason, setReason] = useState("");
  const [rejectingId, setRejectingId] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const [addFrames, setAddFrames] = useState<string[]>([]);
  const [addIndicator, setAddIndicator] = useState(ruleset.indicator_codes[0] ?? "");
  const [addDescription, setAddDescription] = useState("");
  const [addVisibility, setAddVisibility] = useState<"visible" | "needs_measurement">("visible");
  const [showSuperseded, setShowSuperseded] = useState(false);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);

  const load = useCallback(async () => {
    try {
      const fresh = await api.getInspection(inspectionId);
      setDetail(fresh);
      setError("");
      return fresh;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("common.error"));
      return null;
    }
  }, [inspectionId]);

  useEffect(() => {
    void load().then((fresh) => {
      if (fresh) setComponent((current) => current || firstComponent(fresh));
    });
  }, [load]);

  function firstComponent(fresh: Detail): string {
    const withObservations = ruleset.components.find((name) =>
      fresh.observations.some(
        (row) => row.component === name && row.review_status !== "superseded",
      ),
    );
    if (withObservations) return withObservations;
    const withFrames = ruleset.components.find((name) =>
      fresh.clips.some((clip) => clip.component === name),
    );
    return withFrames ?? ruleset.components[0] ?? "";
  }

  const frames = useMemo(() => {
    if (!detail) return [] as string[];
    return detail.clips
      .filter((clip) => clip.component === component)
      .flatMap((clip) => clip.frame_ids);
  }, [detail, component]);

  const observations = useMemo(() => {
    if (!detail) return [] as ObservationRow[];
    return detail.observations.filter(
      (row) =>
        row.component === component && (showSuperseded || row.review_status !== "superseded"),
    );
  }, [detail, component, showSuperseded]);

  const rejected = useMemo(() => {
    if (!detail) return [];
    return detail.rejected_observations.filter((row) => row.component === component);
  }, [detail, component]);

  // SPEC-010: non-indicator observations are listed apart from the indicators.
  const otherCodes = useMemo(
    () => new Set(ruleset.non_indicator_codes ?? []),
    [ruleset.non_indicator_codes],
  );
  const ordered = useMemo(() => {
    const indicators = observations.filter(
      (row) => !otherCodes.has(row.observation.indicator_code),
    );
    const others = observations.filter((row) =>
      otherCodes.has(row.observation.indicator_code),
    );
    return { rows: [...indicators, ...others], firstOther: indicators.length };
  }, [observations, otherCodes]);

  function markViewed(frameId: string) {
    setViewed((current) => {
      if (current.has(frameId)) return current;
      const next = new Set(current);
      next.add(frameId);
      return next;
    });
  }

  async function review(
    row: ObservationRow,
    action: "accept" | "edit" | "reject",
    extra: { edits?: Record<string, unknown>; reason?: string } = {},
  ) {
    setWorking(true);
    setError("");
    try {
      await api.reviewObservation(row.id, { action, ...extra });
      setEditingId(null);
      setRejectingId(null);
      setReason("");
      await load();
      return true;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("common.error"));
      return false;
    } finally {
      setWorking(false);
    }
  }

  async function addMissed(event: React.FormEvent) {
    event.preventDefault();
    if (addFrames.length === 0 || !addDescription.trim()) return;
    setWorking(true);
    setError("");
    try {
      await api.addObservation(inspectionId, {
        component,
        indicator_code: addIndicator,
        description_en: addDescription.trim(),
        frame_ids: addFrames,
        visibility: addVisibility,
        confidence: "high",
      });
      setAdding(false);
      setAddFrames([]);
      setAddDescription("");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("common.error"));
    } finally {
      setWorking(false);
    }
  }

  return (
    <main className="screen">
      <div className="card-head">
        <h1>{t("review.title")}</h1>
        <button type="button" onClick={onAssessment}>
          {t("assessment.title")}
        </button>
      </div>
      <p className="hint">
        {detail ? `${detail.inspection.household_ref} · ${detail.inspection.id}` : t("common.loading")}
      </p>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}

      <IntegrityPanel inspectionId={inspectionId} lang={lang} />

      <label className="field">
        <span>{t("review.component")}</span>
        <select value={component} onChange={(event) => setComponent(event.target.value)}>
          {ruleset.components.map((name) => (
            <option key={name} value={name}>
              {label(lang, "component", name)}
            </option>
          ))}
        </select>
      </label>

      <label className="checkbox">
        <input
          type="checkbox"
          checked={showSuperseded}
          onChange={(event) => setShowSuperseded(event.target.checked)}
        />
        <span>{t("review.superseded_section")}</span>
      </label>

      {!detail ? <p className="hint">{t("common.loading")}</p> : null}
      {detail && observations.length === 0 ? (
        <p className="hint">{t("review.no_observations")}</p>
      ) : null}

      <ul className="list">
        {ordered.rows.map((row, index) => {
          const allViewed = row.observation.frame_ids.every((frameId) => viewed.has(frameId));
          const reviewable = !["rejected", "superseded"].includes(row.review_status);
          const opened = openId === row.id;
          const showOtherHeading =
            index === ordered.firstOther && ordered.rows.length > ordered.firstOther;
          return (
            <Fragment key={row.id}>
            {showOtherHeading ? (
              <li className="group-head">
                <h2>{t("review.other_heading")}</h2>
                <p className="hint">{t("review.other_hint")}</p>
              </li>
            ) : null}
            <li className="card" data-testid={`observation-${row.id}`}>
              <button
                type="button"
                className="card-button"
                aria-expanded={opened}
                onClick={() => setOpenId(opened ? null : row.id)}
              >
                <span className="card-head">
                  <strong>{label(lang, "indicator", row.observation.indicator_code)}</strong>
                  <span className={`chip obs-${row.review_status}`}>
                    {t(`observation_status.${row.review_status}`)}
                  </span>
                </span>
                <span className="body">{row.observation.description_en}</span>
                <span className="hint">{t("review.view_frames")}</span>
              </button>

              <p className="hint">
                {t("review.visibility")}: {row.observation.visibility} ·{" "}
                {row.observation.frame_ids.join(", ")}
              </p>
              {row.source === "officer" ? <p className="hint">{t("review.officer_added")}</p> : null}
              {row.model ? (
                <p className="hint">
                  {t("review.model")}: {row.model}
                </p>
              ) : null}
              {row.recheck ? (
                <p className="hint">
                  {t("review.recheck")}: {t(`review.recheck_${row.recheck.supported === "yes" ? "supported" : row.recheck.supported === "no" ? "unsupported" : "unclear"}`)} —{" "}
                  {row.recheck.reason}
                </p>
              ) : null}
              {row.review_reason && row.review_status !== "superseded" ? (
                <p className="hint">{row.review_reason}</p>
              ) : null}

              {opened ? (
                <div className="frames" data-testid={`frames-${row.id}`}>
                  {row.observation.frame_ids.map((frameId, index) => (
                    <button
                      key={frameId}
                      type="button"
                      className="thumb-button"
                      aria-label={frameId}
                      onClick={() =>
                        setLightbox({ frames: row.observation.frame_ids, index })
                      }
                    >
                      <FrameImage frameId={frameId} alt={frameId} thumb />
                    </button>
                  ))}
                </div>
              ) : null}

              {reviewable ? (
                <>
                  <p className="hint">
                    {t("review.frames_hint", {
                      viewed: row.observation.frame_ids.filter((frameId) => viewed.has(frameId))
                        .length,
                      total: row.observation.frame_ids.length,
                    })}
                  </p>
                  <div className="row wrap">
                    <button
                      type="button"
                      className="primary"
                      disabled={!allViewed || working}
                      title={allViewed ? undefined : t("review.accept_blocked")}
                      onClick={() => void review(row, "accept")}
                    >
                      {t("review.accept")}
                    </button>
                    <button
                      type="button"
                      disabled={working}
                      onClick={() => {
                        if (editingId === row.id) {
                          setEditingId(null);
                          return;
                        }
                        setEditingId(row.id);
                        setRejectingId(null);
                        setEditDescription(row.observation.description_en);
                        setReason("");
                      }}
                    >
                      {t("review.edit")}
                    </button>
                    <button
                      type="button"
                      disabled={working}
                      onClick={() => {
                        setRejectingId(rejectingId === row.id ? null : row.id);
                        setEditingId(null);
                        setReason("");
                      }}
                    >
                      {t("review.reject")}
                    </button>
                  </div>
                  {!allViewed ? <p className="hint">{t("review.accept_blocked")}</p> : null}
                </>
              ) : null}

              {editingId === row.id ? (
                <form
                  className="stack"
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (!reason.trim()) return;
                    void review(row, "edit", {
                      edits: { description_en: editDescription.trim() },
                      reason: reason.trim(),
                    });
                  }}
                >
                  <label className="field">
                    <span>{t("review.description")}</span>
                    <textarea
                      value={editDescription}
                      onChange={(event) => setEditDescription(event.target.value)}
                      maxLength={200}
                    />
                  </label>
                  <label className="field">
                    <span>{t("review.reason")}</span>
                    <input value={reason} onChange={(event) => setReason(event.target.value)} />
                  </label>
                  <div className="row">
                    <button type="submit" className="primary" disabled={!reason.trim() || working}>
                      {t("review.save_edit")}
                    </button>
                    <button type="button" onClick={() => setEditingId(null)}>
                      {t("action.cancel")}
                    </button>
                  </div>
                </form>
              ) : null}

              {rejectingId === row.id ? (
                <form
                  className="stack"
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (!reason.trim()) return;
                    void review(row, "reject", { reason: reason.trim() });
                  }}
                >
                  <label className="field">
                    <span>{t("review.reason")}</span>
                    <input value={reason} onChange={(event) => setReason(event.target.value)} />
                  </label>
                  <div className="row">
                    <button type="submit" disabled={!reason.trim() || working}>
                      {t("review.confirm_reject")}
                    </button>
                    <button type="button" onClick={() => setRejectingId(null)}>
                      {t("action.cancel")}
                    </button>
                  </div>
                </form>
              ) : null}
            </li>
            </Fragment>
          );
        })}
      </ul>

      <section className="card">
        <div className="card-head">
          <h2>{t("review.add_missed")}</h2>
          <button type="button" onClick={() => setAdding(!adding)}>
            {adding ? t("action.cancel") : t("review.add_missed")}
          </button>
        </div>
        {adding ? (
          <form className="stack" onSubmit={addMissed}>
            <fieldset className="field">
              <legend>{t("review.pick_frames")}</legend>
              <div className="thumbs pick">
                {frames.map((frameId) => (
                  <label key={frameId} className="pick-item">
                    <input
                      type="checkbox"
                      checked={addFrames.includes(frameId)}
                      onChange={(event) =>
                        setAddFrames((current) =>
                          event.target.checked
                            ? [...current, frameId]
                            : current.filter((item) => item !== frameId),
                        )
                      }
                    />
                    <FrameImage frameId={frameId} alt={frameId} />
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="field">
              <span>{t("review.indicator")}</span>
              <select value={addIndicator} onChange={(event) => setAddIndicator(event.target.value)}>
                {ruleset.indicator_codes.map((code) => (
                  <option key={code} value={code}>
                    {label(lang, "indicator", code)}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>{t("review.description")}</span>
              <textarea
                value={addDescription}
                onChange={(event) => setAddDescription(event.target.value)}
                maxLength={200}
                required
              />
            </label>
            <label className="field">
              <span>{t("review.visibility")}</span>
              <select
                value={addVisibility}
                onChange={(event) =>
                  setAddVisibility(event.target.value as "visible" | "needs_measurement")
                }
              >
                <option value="visible">visible</option>
                <option value="needs_measurement">needs_measurement</option>
              </select>
            </label>
            <button type="submit" className="primary" disabled={working || !addFrames.length}>
              {t("review.add")}
            </button>
          </form>
        ) : null}
      </section>

      {lightbox ? (
        <Lightbox
          frames={lightbox.frames}
          index={lightbox.index}
          lang={lang}
          onIndex={(index) =>
            setLightbox((current) => (current ? { ...current, index } : current))
          }
          onClose={() => setLightbox(null)}
          onViewed={markViewed}
        />
      ) : null}

      {rejected.length ? (
        <details className="card">
          <summary>
            {t("review.rejected_section")} ({rejected.length})
          </summary>
          <ul className="list">
            {rejected.map((row) => (
              <li key={`rejected-${row.id}`}>
                <strong>{row.observation.description_en}</strong>
                <p className="hint">{row.reason}</p>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </main>
  );
}

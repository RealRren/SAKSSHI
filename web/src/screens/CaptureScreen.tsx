import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "../api";
import { FrameImage } from "../components/FrameImage";
import { IntegrityPanel } from "../components/IntegrityPanel";
import { type Lang, label, translate } from "../i18n";
import type { Detail, Ruleset } from "../types";

type Props = {
  inspectionId: string;
  lang: Lang;
  ruleset: Ruleset;
  onReview: () => void;
};

type Busy = Record<string, "uploading" | "analysing" | undefined>;

export function CaptureScreen({ inspectionId, lang, ruleset, onReview }: Props) {
  const t = (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<Busy>({});
  const [messages, setMessages] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    try {
      setDetail(await api.getInspection(inspectionId));
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("common.error"));
    }
  }, [inspectionId]);

  useEffect(() => {
    void load();
  }, [load]);

  function framesFor(component: string): string[] {
    if (!detail) return [];
    return detail.clips
      .filter((clip) => clip.component === component)
      .flatMap((clip) => clip.frame_ids);
  }

  async function upload(component: string, file: File | undefined) {
    if (!file) return;
    setBusy((current) => ({ ...current, [component]: "uploading" }));
    setMessages((current) => ({ ...current, [component]: "" }));
    try {
      await api.uploadClip(inspectionId, component, file);
      await load();
    } catch (caught) {
      setMessages((current) => ({
        ...current,
        [component]: caught instanceof Error ? caught.message : t("common.error"),
      }));
    } finally {
      setBusy((current) => ({ ...current, [component]: undefined }));
    }
  }

  async function analyse(component: string) {
    setBusy((current) => ({ ...current, [component]: "analysing" }));
    setMessages((current) => ({ ...current, [component]: "" }));
    try {
      const result = await api.extractComponent(inspectionId, component);
      setMessages((current) => ({
        ...current,
        [component]: t("capture.result", {
          stored: result.stored.length,
          rejected: result.rejected.length,
        }),
      }));
      await load();
    } catch (caught) {
      const timedOut = caught instanceof ApiError && caught.detail === "timeout";
      setMessages((current) => ({
        ...current,
        [component]: timedOut
          ? t("capture.timeout")
          : caught instanceof Error
            ? caught.message
            : t("common.error"),
      }));
    } finally {
      setBusy((current) => ({ ...current, [component]: undefined }));
    }
  }

  return (
    <main className="screen">
      <div className="card-head">
        <h1>{t("capture.title")}</h1>
        <button type="button" onClick={onReview}>
          {t("capture.review")}
        </button>
      </div>
      {detail ? (
        <p className="hint">
          {detail.inspection.household_ref} · {detail.inspection.id}
        </p>
      ) : null}
      <p className="guidance">{t("capture.guidance")}</p>
      {error ? <p className="error">{error}</p> : null}

      <IntegrityPanel inspectionId={inspectionId} lang={lang} />

      <ul className="list">
        {ruleset.components.map((component) => {
          const frames = framesFor(component);
          const state = busy[component];
          return (
            <li key={component} className="card" data-testid={`component-${component}`}>
              <div className="card-head">
                <h2>{label(lang, "component", component)}</h2>
                <span className="hint">{t("capture.frames", { n: frames.length })}</span>
              </div>

              {frames.length ? (
                <div className="thumbs">
                  {frames.map((frameId) => (
                    <FrameImage key={frameId} frameId={frameId} alt={frameId} />
                  ))}
                </div>
              ) : (
                <p className="hint">{t("capture.no_media")}</p>
              )}

              <label className="field">
                <span>{t("capture.add")}</span>
                <input
                  type="file"
                  accept="video/*,image/*"
                  capture="environment"
                  aria-label={`${label(lang, "component", component)}: ${t("capture.add")}`}
                  onChange={(event) => {
                    void upload(component, event.target.files?.[0]);
                    event.target.value = "";
                  }}
                />
              </label>
              {state === "uploading" ? <p className="hint">{t("capture.uploading")}</p> : null}

              <button
                type="button"
                className="primary"
                disabled={frames.length === 0 || Boolean(state)}
                onClick={() => void analyse(component)}
              >
                {state === "analysing" ? t("capture.analysing") : t("capture.analyse")}
              </button>
              {messages[component] ? <p className="hint">{messages[component]}</p> : null}
            </li>
          );
        })}
      </ul>
    </main>
  );
}

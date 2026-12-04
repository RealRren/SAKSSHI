import { useCallback, useEffect, useState } from "react";

import { api } from "../api";
import { FrameImage } from "../components/FrameImage";
import { IntegrityPanel } from "../components/IntegrityPanel";
import { VoiceNoteRecorder } from "../components/VoiceNoteRecorder";
import { errorMessage } from "../errors";
import { type Lang, label, translate } from "../i18n";
import type { Detail, Note, Ruleset } from "../types";

type Props = {
  inspectionId: string;
  lang: Lang;
  ruleset: Ruleset;
  onReview: () => void;
};

type Busy = Record<string, "uploading" | "analysing" | undefined>;

/** Play a note's audio through an authenticated fetch (an <audio src> cannot send the header). */
function NoteAudio({ noteId, labelText }: { noteId: number; labelText: string }) {
  const [url, setUrl] = useState("");

  useEffect(() => {
    let alive = true;
    let objectUrl = "";
    api
      .fetchNoteAudio(noteId)
      .then((blob) => {
        if (!alive) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => {
        // The summary still shows if the audio cannot be fetched.
      });
    return () => {
      alive = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [noteId]);

  return url ? <audio controls src={url} aria-label={labelText} /> : null;
}

export function CaptureScreen({ inspectionId, lang, ruleset, onReview }: Props) {
  const t = (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<Busy>({});
  const [progress, setProgress] = useState<Record<string, number | null | undefined>>({});
  const [elapsed, setElapsed] = useState(0);
  const analysing = Object.values(busy).includes("analysing");

  useEffect(() => {
    if (!analysing) {
      setElapsed(0);
      return;
    }
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [analysing]);
  const [messages, setMessages] = useState<Record<string, string>>({});
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [noteMessages, setNoteMessages] = useState<Record<string, string>>({});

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

  function latestNote(component: string): Note | undefined {
    const notes = (detail?.notes ?? []).filter((note) => note.component === component);
    return notes[notes.length - 1];
  }

  async function upload(component: string, file: File | undefined) {
    if (!file) return;
    setBusy((current) => ({ ...current, [component]: "uploading" }));
    setProgress((current) => ({ ...current, [component]: null }));
    setMessages((current) => ({ ...current, [component]: "" }));
    try {
      await api.uploadClip(inspectionId, component, file, (percent) => {
        setProgress((current) => ({ ...current, [component]: percent }));
      });
      await load();
    } catch (caught) {
      setMessages((current) => ({ ...current, [component]: errorMessage(caught, t) }));
    } finally {
      setBusy((current) => ({ ...current, [component]: undefined }));
      setProgress((current) => ({ ...current, [component]: undefined }));
    }
  }

  async function analyse(component: string) {
    setBusy((current) => ({ ...current, [component]: "analysing" }));
    setMessages((current) => ({ ...current, [component]: "" }));
    try {
      const result = await api.extractComponent(inspectionId, component);
      const parts = [
        t("capture.result", { stored: result.stored.length, rejected: result.rejected.length }),
      ];
      if (result.stored.length === 0 && result.rejected.length === 0) parts.push(t("capture.no_findings"));
      if (result.retries) parts.push(t("capture.retried", { n: result.retries }));
      setMessages((current) => ({ ...current, [component]: parts.join(" ") }));
      await load();
    } catch (caught) {
      setMessages((current) => ({ ...current, [component]: errorMessage(caught, t) }));
    } finally {
      setBusy((current) => ({ ...current, [component]: undefined }));
    }
  }

  async function saveTypedNote(component: string) {
    const text = (drafts[component] ?? "").trim();
    if (!text) return;
    setNoteMessages((current) => ({ ...current, [component]: "" }));
    try {
      await api.addTypedNote(
        inspectionId,
        component,
        text,
        detail?.inspection.language ?? lang,
      );
      setDrafts((current) => ({ ...current, [component]: "" }));
      await load();
      setNoteMessages((current) => ({
        ...current,
        [component]: t("capture.notes.saved"),
      }));
    } catch (caught) {
      setNoteMessages((current) => ({
        ...current,
        [component]: caught instanceof Error ? caught.message : t("common.error"),
      }));
    }
  }

  async function saveVoiceNote(component: string, audio: Blob) {
    await api.addVoiceNote(
      inspectionId,
      component,
      audio,
      detail?.inspection.language ?? lang,
    );
    await load();
    setNoteMessages((current) => ({
      ...current,
      [component]: t("capture.notes.saved"),
    }));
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
          const uploadPercent = progress[component];
          const uploadLabel =
            uploadPercent != null
              ? t("capture.uploading_percent", { percent: uploadPercent })
              : t("capture.uploading");
          const latest = latestNote(component);
          const draft = drafts[component] ?? "";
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
              {state === "uploading" ? (
                <div className="upload-progress">
                  <progress
                    max={uploadPercent != null ? 100 : undefined}
                    value={uploadPercent ?? undefined}
                    aria-label={uploadLabel}
                  />
                  <p className="hint">{uploadLabel}</p>
                </div>
              ) : null}

              <button
                type="button"
                className="primary"
                disabled={frames.length === 0 || Boolean(state)}
                onClick={() => void analyse(component)}
              >
                {state === "analysing" ? t("capture.elapsed", { s: elapsed }) : t("capture.analyse")}
              </button>
              {state === "analysing" ? (
                <p className="hint" role="status">
                  {elapsed >= 15 ? t("capture.busy_hint") : t("capture.analysing")}
                </p>
              ) : null}
              {messages[component] ? <p className="hint">{messages[component]}</p> : null}

              <section className="note-block" data-testid={`notes-${component}`}>
                <h3>{t("capture.notes.heading")}</h3>
                <p className="hint">{t("capture.notes.hint")}</p>
                {latest ? (
                  <div className="latest-note">
                    <p className="hint">
                      {t("capture.notes.latest")} ·{" "}
                      {t("capture.notes.by", { reviewer: latest.created_by })}
                    </p>
                    {latest.kind === "typed" ? (
                      <p>{latest.text}</p>
                    ) : latest.summary?.intelligible &&
                      latest.summary.english_summary ? (
                      <>
                        <p>{latest.summary.english_summary}</p>
                        <p className="hint">{t("capture.notes.summary_label")}</p>
                      </>
                    ) : (
                      <p className="hint">{t("capture.notes.unprocessed")}</p>
                    )}
                    {latest.has_audio ? (
                      <NoteAudio
                        noteId={latest.id}
                        labelText={t("capture.notes.summary_label")}
                      />
                    ) : null}
                  </div>
                ) : (
                  <p className="hint">{t("capture.notes.none")}</p>
                )}
                <label className="field">
                  <span>{t("capture.notes.heading")}</span>
                  <textarea
                    value={draft}
                    rows={2}
                    placeholder={t("capture.notes.placeholder")}
                    onChange={(event) =>
                      setDrafts((current) => ({
                        ...current,
                        [component]: event.target.value,
                      }))
                    }
                  />
                </label>
                <div className="row wrap">
                  <button
                    type="button"
                    disabled={!draft.trim()}
                    onClick={() => void saveTypedNote(component)}
                  >
                    {t("capture.notes.save")}
                  </button>
                  <VoiceNoteRecorder
                    lang={lang}
                    onRecorded={(audio) => saveVoiceNote(component, audio)}
                  />
                </div>
                {noteMessages[component] ? (
                  <p className="hint">{noteMessages[component]}</p>
                ) : null}
              </section>
            </li>
          );
        })}
      </ul>
    </main>
  );
}

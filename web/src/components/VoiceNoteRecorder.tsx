import { useCallback, useEffect, useRef, useState } from "react";

import { type Lang, translate } from "../i18n";

const MAX_SECONDS = 60;

type Props = {
  lang: Lang;
  disabled?: boolean;
  /** Called with the recorded audio; the parent uploads it and resolves when done. */
  onRecorded: (audio: Blob) => Promise<void>;
};

/** Record a voice note (max 60 s) in the browser and hand the blob to the parent. */
export function VoiceNoteRecorder({ lang, disabled, onRecorded }: Props) {
  const t = (key: string, vars?: Record<string, string | number>) =>
    translate(lang, key, vars);
  const [state, setState] = useState<"idle" | "recording" | "uploading">("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const stop = useCallback(() => {
    clearTimer();
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
  }, [clearTimer]);

  useEffect(() => {
    if (state === "recording" && seconds >= MAX_SECONDS) stop();
  }, [seconds, state, stop]);

  useEffect(
    () => () => {
      clearTimer();
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") recorder.stop();
      streamRef.current?.getTracks().forEach((track) => track.stop());
    },
    [clearTimer],
  );

  async function start() {
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (event: BlobEvent) => {
        if (event.data && event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        const audio = new Blob(chunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        setState("uploading");
        void onRecorded(audio)
          .catch((caught: unknown) => {
            setError(caught instanceof Error ? caught.message : t("common.error"));
          })
          .finally(() => {
            setState("idle");
            setSeconds(0);
          });
      };
      recorder.start();
      recorderRef.current = recorder;
      setState("recording");
      setSeconds(0);
      timerRef.current = window.setInterval(
        () => setSeconds((value) => Math.min(value + 1, MAX_SECONDS)),
        1000,
      );
    } catch {
      setError(t("capture.notes.mic_denied"));
      setState("idle");
    }
  }

  return (
    <div className="note-recorder">
      <div className="row wrap">
        {state === "recording" ? (
          <button type="button" className="danger" onClick={stop}>
            {t("capture.notes.stop")}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => void start()}
            disabled={disabled || state === "uploading"}
          >
            {t("capture.notes.record")}
          </button>
        )}
        {state === "recording" ? (
          <span className="hint" role="timer">
            {t("capture.notes.recording", { n: seconds })}
          </span>
        ) : null}
        {state === "uploading" ? (
          <span className="hint">{t("capture.notes.uploading")}</span>
        ) : null}
      </div>
      {error ? <p className="error">{error}</p> : null}
    </div>
  );
}

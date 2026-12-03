import { useCallback, useEffect, useState } from "react";

import { api } from "../api";
import { type Lang, label, translate } from "../i18n";
import type { IntegrityFlag } from "../types";
import { FrameImage } from "./FrameImage";

type Props = {
  inspectionId: string;
  lang: Lang;
};

function text(evidence: Record<string, unknown>, key: string): string | null {
  const value = evidence[key];
  return typeof value === "string" && value ? value : null;
}

/**
 * Integrity flags are information, not verdicts: this panel only lists them,
 * shows the compared frames and lets an officer acknowledge one with a reason.
 */
export function IntegrityPanel({ inspectionId, lang }: Props) {
  const t = (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars);
  const [flags, setFlags] = useState<IntegrityFlag[]>([]);
  const [reasons, setReasons] = useState<Record<number, string>>({});
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);

  const load = useCallback(async () => {
    try {
      const response = await api.listIntegrity(inspectionId);
      setFlags(response.flags);
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("common.error"));
    }
  }, [inspectionId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function rerun() {
    setWorking(true);
    try {
      const response = await api.rerunIntegrity(inspectionId);
      setFlags(response.flags);
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("common.error"));
    } finally {
      setWorking(false);
    }
  }

  async function acknowledge(flag: IntegrityFlag) {
    const reason = (reasons[flag.id] ?? "").trim();
    if (!reason) return;
    setWorking(true);
    try {
      await api.acknowledgeIntegrityFlag(flag.id, reason);
      setReasons((current) => ({ ...current, [flag.id]: "" }));
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("common.error"));
    } finally {
      setWorking(false);
    }
  }

  const open = flags.filter((flag) => flag.status === "open").length;

  return (
    <section className="card" data-testid="integrity-panel">
      <div className="card-head">
        <h2>{t("integrity.heading")}</h2>
        <div className="row wrap">
          <span className="chip">{t("integrity.open_count", { n: open })}</span>
          <button type="button" onClick={() => void rerun()} disabled={working}>
            {t("integrity.rerun")}
          </button>
        </div>
      </div>
      <p className="hint">{t("integrity.note")}</p>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      {flags.length === 0 ? <p className="hint">{t("integrity.none")}</p> : null}

      <ul className="list">
        {flags.map((flag) => {
          const evidence = flag.evidence ?? {};
          const frameId = text(evidence, "frame_id");
          const otherFrameId = text(evidence, "other_frame_id");
          const distance = typeof evidence.distance === "number" ? evidence.distance : null;
          return (
            <li key={flag.id} className="card" data-testid={`integrity-flag-${flag.id}`}>
              <div className="card-head">
                <strong>{label(lang, "integrity_code", flag.code)}</strong>
                <span className={`chip severity-${flag.severity}`}>
                  {t(`integrity_severity.${flag.severity}`)}
                </span>
              </div>
              <p className="hint">
                {flag.component ? `${label(lang, "component", flag.component)} · ` : ""}
                {t(`integrity_status.${flag.status}`)}
              </p>
              <p>{flag.explanation}</p>

              {frameId || otherFrameId ? (
                <div className="thumbs">
                  {frameId ? (
                    <figure>
                      <FrameImage frameId={frameId} alt={frameId} thumb />
                      <figcaption className="hint">{frameId}</figcaption>
                    </figure>
                  ) : null}
                  {otherFrameId ? (
                    <figure>
                      <FrameImage frameId={otherFrameId} alt={otherFrameId} thumb />
                      <figcaption className="hint">{otherFrameId}</figcaption>
                    </figure>
                  ) : null}
                </div>
              ) : null}
              {distance !== null ? (
                <p className="hint">{t("integrity.distance", { distance })}</p>
              ) : null}

              {flag.status === "acknowledged" ? (
                <p className="hint">
                  {t("integrity.acknowledged_by", {
                    reviewer: flag.ack_by ?? "",
                    reason: flag.ack_reason ?? "",
                  })}
                </p>
              ) : (
                <form
                  className="stack"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void acknowledge(flag);
                  }}
                >
                  <label className="field">
                    <span>{t("integrity.reason")}</span>
                    <input
                      value={reasons[flag.id] ?? ""}
                      onChange={(event) =>
                        setReasons((current) => ({ ...current, [flag.id]: event.target.value }))
                      }
                    />
                  </label>
                  <button
                    type="submit"
                    disabled={working || !(reasons[flag.id] ?? "").trim()}
                  >
                    {t("integrity.acknowledge")}
                  </button>
                </form>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

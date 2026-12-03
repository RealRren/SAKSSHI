import { type Lang, translate } from "../i18n";
import { FrameImage } from "./FrameImage";

type Props = {
  frames: string[];
  index: number;
  lang: Lang;
  onIndex: (index: number) => void;
  onClose: () => void;
  onViewed: (frameId: string) => void;
};

/**
 * Opens the full-size frame. Only this view counts as a view (D9); the backend
 * logs `frame_viewed` for it, and its `onShown` marks the frame in the screen.
 */
export function Lightbox({ frames, index, lang, onIndex, onClose, onViewed }: Props) {
  const t = (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars);
  const frameId = frames[index];

  return (
    <div
      className="lightbox"
      role="dialog"
      aria-modal="true"
      aria-label={frameId}
      data-testid="lightbox"
    >
      <div className="lightbox-bar">
        <span className="hint">
          {index + 1} / {frames.length} · {frameId}
        </span>
        <button type="button" onClick={onClose}>
          {t("lightbox.close")}
        </button>
      </div>
      <FrameImage
        key={frameId}
        frameId={frameId}
        alt={frameId}
        thumb={false}
        onShown={onViewed}
        className="lightbox-image"
      />
      <div className="row wrap lightbox-nav">
        <button
          type="button"
          disabled={index === 0}
          onClick={() => onIndex(index - 1)}
        >
          {t("lightbox.previous")}
        </button>
        <button
          type="button"
          disabled={index === frames.length - 1}
          onClick={() => onIndex(index + 1)}
        >
          {t("lightbox.next")}
        </button>
      </div>
    </div>
  );
}

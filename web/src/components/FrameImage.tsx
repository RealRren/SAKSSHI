import { useEffect, useRef, useState } from "react";

import { fetchFrameBlob } from "../api";

type Props = {
  frameId: string;
  alt: string;
  onShown?: (frameId: string) => void;
  className?: string;
  /** Grids and cards use the downscaled copy, which never counts as a view (D9). */
  thumb?: boolean;
};

/** Frames need the X-Reviewer header, so they are fetched and shown from a blob URL. */
export function FrameImage({ frameId, alt, onShown, className, thumb = true }: Props) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const shown = useRef(onShown);
  shown.current = onShown;

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    setUrl(null);
    setFailed(false);
    fetchFrameBlob(frameId, { thumb })
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
        shown.current?.(frameId);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [frameId, thumb]);

  if (failed) {
    return <div className={`frame frame-failed ${className ?? ""}`}>!</div>;
  }
  if (!url) {
    return <div className={`frame frame-loading ${className ?? ""}`} aria-busy="true" />;
  }
  return <img className={`frame ${className ?? ""}`} src={url} alt={alt} />;
}

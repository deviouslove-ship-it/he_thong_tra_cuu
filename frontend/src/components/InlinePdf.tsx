import { useEffect, useRef, useState } from "react";
import { BookOpen, X } from "lucide-react";
import { fetchCitationPdf, fetchOriginalFile } from "../api/client";

interface Source {
  url: string;
  accessToken: string;
  page: number;
  converted?: boolean;
}

function OriginalPage({ url, accessToken, page, converted }: Source) {
  const [src, setSrc] = useState("");
  const [error, setError] = useState("");
  const frame = useRef<HTMLIFrameElement>(null);
  const [pdf, setPdf] = useState<Blob>();
  const [fitWidth, setFitWidth] = useState(0);

  useEffect(() => {
    if (!pdf) return;
    const objectUrl = URL.createObjectURL(pdf);
    setSrc(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [pdf, fitWidth]);

  // The native PDF viewer computes FitH once. Refit after a pane resize
  // using the same blob, without another request for the source document.
  useEffect(() => {
    const pane = frame.current?.parentElement;
    if (!pane || typeof ResizeObserver === "undefined") return;
    let width = pane.clientWidth;
    let timer: number | undefined;
    const observer = new ResizeObserver(() => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        const next = pane.clientWidth;
        if (next && Math.abs(next - width) >= 16) {
          width = next;
          setFitWidth(next);
        }
      }, 200);
    });
    observer.observe(pane);
    return () => {
      observer.disconnect();
      window.clearTimeout(timer);
    };
  }, [src]);
  useEffect(() => {
    let active = true;
    const request = converted
      ? fetchCitationPdf(url, accessToken).then((blob) => ({ format: "pdf", blob }))
      : fetchOriginalFile(url, { accessToken });
    request.then((file) => {
      if (!active) return;
      if (file.format !== "pdf") throw new Error("Tệp gốc không phải PDF.");
      setPdf(file.blob);
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason.message : "Không mở được tệp gốc.");
    });
    return () => {
      active = false;
    };
  }, [url, accessToken, converted]);
  if (error) return <p role="alert" className="status-pill status-danger">{error}</p>;
  if (!src) return <p role="status">Đang mở trang {page}…</p>;
  return <iframe ref={frame} key={src} className="pdf-frame" src={src + "#page=" + page + "&view=FitH"}
    title={`${converted ? "Bản PDF chuyển đổi" : "Bản gốc"} tại trang ${page}`} />;
}

export function InlinePdf(props: Source) {
  const [open, setOpen] = useState(false);
  const Icon = open ? X : BookOpen;
  return (
    <div className="inline-pdf">
      <button aria-expanded={open} className="secondary-button btn-compact" type="button"
        onClick={() => setOpen(!open)}>
        <Icon aria-hidden="true" size={16} />
        {open ? "Đóng bản xem trước" : `${props.converted ? "Xem PDF chuyển đổi" : "Xem tại đây"} · Trang ${props.page}`}
      </button>
      {open && <OriginalPage key={props.url} {...props} />}
    </div>
  );
}

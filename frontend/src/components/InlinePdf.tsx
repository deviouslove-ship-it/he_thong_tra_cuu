import { useEffect, useState } from "react";
import { BookOpen, X } from "lucide-react";
import { fetchOriginalFile } from "../api/client";

interface Source {
  url: string;
  accessToken: string;
  page: number;
}

function OriginalPage({ url, accessToken, page }: Source) {
  const [src, setSrc] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    let objectUrl: string | undefined;
    fetchOriginalFile(url, { accessToken }).then((file) => {
      if (!active) return;
      if (file.format !== "pdf") throw new Error("Tệp gốc không phải PDF.");
      objectUrl = URL.createObjectURL(file.blob);
      setSrc(objectUrl);
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason.message : "Không mở được tệp gốc.");
    });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url, accessToken]);
  if (error) return <p role="alert" className="status-pill status-danger">{error}</p>;
  if (!src) return <p role="status">Đang mở trang {page}…</p>;
  return <iframe className="pdf-frame" src={src + "#page=" + page + "&view=FitH"}
    title={`Bản gốc tại trang ${page}`} />;
}

export function InlinePdf(props: Source) {
  const [open, setOpen] = useState(false);
  const Icon = open ? X : BookOpen;
  return (
    <div className="inline-pdf">
      <button aria-expanded={open} className="secondary-button btn-compact" type="button"
        onClick={() => setOpen(!open)}>
        <Icon aria-hidden="true" size={16} />
        {open ? "Đóng bản xem trước" : `Xem tại đây · Trang ${props.page}`}
      </button>
      {open && <OriginalPage key={props.url} {...props} />}
    </div>
  );
}

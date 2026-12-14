import { useCallback, useEffect, useRef, useState } from "react";
import { Sparkles, Square } from "lucide-react";

import { ApiRequestError, runSynthesis, type SynthesisResult } from "../api/client";
import { AiAnswerView } from "./AiAnswerView";

interface AiInterpretationProps {
  accessToken?: string;
  resultSetId?: string | null;
  onExpired: () => void;
  /** When true, runs automatically in parallel as soon as resultSetId is ready. */
  autoRun?: boolean;
  /** Compact Google AI Overview mode for the left chat pane. */
  compactInline?: boolean;
  onCiteEvidence?: (evidenceId: string) => void;
  onFollowUp?: (question: string) => void;
  onResultChange?: (result: SynthesisResult | undefined) => void;
}

/**
 * "Diễn giải AI" (G4) for the question just asked.  The server picks only the
 * clauses that answer what is asked, the configured model explains them, and every
 * statement passes the code checks before it is shown.  "Diễn giải tiếp" interprets
 * the next documents only.
 */
export function AiInterpretation({
  accessToken,
  resultSetId,
  onExpired,
  autoRun = false,
  compactInline = false,
  onCiteEvidence,
  onFollowUp,
  onResultChange,
}: AiInterpretationProps) {
  const [result, setResult] = useState<SynthesisResult>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const active = useRef(false);
  const abortRef = useRef<AbortController | null>(null);
  const autoTriggeredForRef = useRef<string | null>(null);
  const onExpiredRef = useRef(onExpired);
  const onResultChangeRef = useRef(onResultChange);

  useEffect(() => {
    onExpiredRef.current = onExpired;
  }, [onExpired]);

  useEffect(() => {
    onResultChangeRef.current = onResultChange;
  }, [onResultChange]);

  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      abortRef.current?.abort();
    };
  }, []);

  const run = useCallback(
    async (next: boolean) => {
      if (!resultSetId || !accessToken) return;
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setBusy(true);
      setError(undefined);
      try {
        const response = await runSynthesis(
          accessToken,
          { result_set_id: resultSetId, only_relevant: true, restart: !next },
          { signal: controller.signal },
        );
        if (!controller.signal.aborted && active.current) {
          setResult(response);
          onResultChangeRef.current?.(response);
        }
      } catch (caught) {
        if (controller.signal.aborted || !active.current) return;
        if (caught instanceof ApiRequestError && caught.code === "RESULT_SET_EXPIRED") {
          onExpiredRef.current();
        } else {
          setError(caught instanceof Error ? caught.message : "Không diễn giải được lúc này.");
        }
      } finally {
        if (abortRef.current === controller) setBusy(false);
      }
    },
    [accessToken, resultSetId],
  );

  useEffect(() => {
    if (!autoRun || !resultSetId || !accessToken) return;
    if (autoTriggeredForRef.current === resultSetId) return;
    autoTriggeredForRef.current = resultSetId;
    void run(false);
    const automatic = abortRef.current;
    return () => {
      // A newer question supersedes only this automatic request, never a manual one.
      if (automatic && abortRef.current === automatic) {
        automatic.abort();
        autoTriggeredForRef.current = null;
      }
    };
  }, [accessToken, autoRun, resultSetId, run]);

  if (!resultSetId || !accessToken) return null;

  const stop = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setBusy(false);
  };

  return (
    <div className={`ai-interpretation${compactInline ? " ai-interpretation-inline" : ""}`}>
      {!result && !busy && (
        <button
          className="secondary-button ai-trigger-button"
          disabled={busy}
          onClick={() => void run(false)}
          type="button"
        >
          {compactInline && <Sparkles aria-hidden="true" size={14} strokeWidth={2} />}
          Diễn giải AI
        </button>
      )}
      {busy && !result && (
        <div className="ai-overview-loading" role="status">
          <Sparkles aria-hidden="true" className="ai-overview-icon is-pulsing" size={15} strokeWidth={2} />
          <span>
            {compactInline
              ? "Đang tạo tổng quan AI và kiểm chứng song song với căn cứ…"
              : "Đang chọn điều khoản trả lời đúng câu hỏi và diễn giải; có thể mất đến một phút với mô hình chạy trên máy."}
          </span>
          <button
            aria-label="Dừng diễn giải AI"
            className="ai-stop-btn"
            onClick={stop}
            type="button"
          >
            <Square aria-hidden="true" size={11} strokeWidth={2.2} />
            Dừng
          </button>
        </div>
      )}
      {error && (
        <p className="status-pill status-danger" role="alert">
          {error}
        </p>
      )}
      {result?.answer && (
        <AiAnswerView
          accessToken={accessToken}
          busy={busy}
          compactInline={compactInline}
          onCiteEvidence={onCiteEvidence}
          onContinue={() => void run(true)}
          onFollowUp={onFollowUp}
          result={result}
        />
      )}
      {result && !result.answer && result.coverage?.message && (
        <p className="evidence-meta">{result.coverage.message}</p>
      )}
    </div>
  );
}

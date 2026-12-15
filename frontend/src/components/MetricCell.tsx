// Draw only an explicit standalone percentage. Never infer units from a title,
// parse narrative text, or calculate a new figure from an approximate value.
export function MetricCell({ text }: { text: string }) {
  const match = /^(\d{1,3}(?:[,.]\d{1,2})?)\s*%$/u.exec(text.trim());
  const value = match ? Number(match[1].replace(",", ".")) : NaN;
  return (
    <td>
      {value >= 0 && value <= 100 && (
        <span className="metric-track" aria-hidden="true">
          <span style={{ width: `${value}%` }} />
        </span>
      )}
      {text}
    </td>
  );
}

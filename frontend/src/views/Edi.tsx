import type { EdiTransaction, Result } from "../types";
import { Section, StatusTag, Unavailable } from "../components/ui";

export function EdiView({ result }: { result: Result<EdiTransaction[]> }) {
  if (!result.ok || !result.data) {
    return <Unavailable title="EDI" service="the EDI simulator" />;
  }
  return (
    <>
      <Section title="EDI transaction monitor" hint="X12 850 · 855 · 856 · 810" />
      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              <th>Document</th>
              <th>Type</th>
              <th>Partner</th>
              <th>Order</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {result.data.map((row) => (
              <tr key={row.id}>
                <td>{row.id}</td>
                <td>{row.document_type}</td>
                <td>{row.partner}</td>
                <td>{row.order_id}</td>
                <td><StatusTag value={row.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="top-gap">
          <a href="http://localhost:8107/docs" target="_blank" rel="noopener">Create EDI messages through API console ↗</a>
        </p>
      </div>
    </>
  );
}

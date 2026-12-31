import type { Prediction, Result } from "../types";
import { Card, KeyValues, Section, Unavailable } from "../components/ui";

export function AnalyticsView({ result }: { result: Result<Prediction> | null }) {
  const prediction = result?.data;
  return (
    <>
      <Section title="Predictive analytics" hint="Databricks-like inference interface" />
      {prediction ? (
        <Card title={`Delivery risk for ${prediction.order_id}`}>
          <p className="muted">A deterministic rules demo, not a trained predictive model.</p>
          <div className="stat top-gap">
            <div className="key">Probability (demo score)</div>
            <div className="val">{(prediction.delay_probability * 100).toFixed(1)}%</div>
          </div>
          <KeyValues
            items={[
              ["Risk level", prediction.risk_level],
              ["Model version", prediction.model_version],
              ["Model type", prediction.model_type],
            ]}
          />
        </Card>
      ) : (
        <Unavailable title="Analytics" service="the analytics simulator" />
      )}
    </>
  );
}

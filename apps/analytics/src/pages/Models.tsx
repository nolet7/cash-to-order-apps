import { useState } from "react";
import { Button, Notice, PageHeader, Panel } from "@lsk/ui";
import { hasAnyRole, ML_OPS } from "../lib/auth";
import { useModels, useRunJob } from "../lib/queries";

export function ModelsPage() {
  const models = useModels();
  const train = useRunJob("train");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canTrain = hasAnyRole(ML_OPS);

  return (
    <>
      <PageHeader title="Model registry">
        Five traditional models trained on the gold layer. Each is evaluated on the most recent 30% of time and compared with a simple baseline. Metrics are measured, not typed in.
      </PageHeader>
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {canTrain && (
        <div className="mb-4">
          <Button
            disabled={train.isPending}
            onClick={() => train.mutate(undefined, {
              onSuccess: () => setMessage({ tone: "success", text: "Training finished. New versions are listed below." }),
              onError: (caught) => setMessage({ tone: "error", text: caught.message }),
            })}
          >
            {train.isPending ? "Training…" : "Train all models (new versions)"}
          </Button>
        </div>
      )}
      {models.error && <Notice tone="error">{models.error.message}</Notice>}
      <div className="grid gap-4 xl:grid-cols-2">
        {models.data?.items.map((model) => (
          <Panel key={model.name} title={`${model.name.replace(/_/g, " ")} · v${model.version}`}>
            <p className="mb-2 text-sm text-muted">{model.description} Target: {model.target}. {model.algorithm}.</p>
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase text-muted">
                <tr><th className="py-1">Metric</th><th className="py-1 text-right">Model</th><th className="py-1 text-right">Baseline</th></tr>
              </thead>
              <tbody>
                {Object.entries(model.metrics).map(([metric, value]) => (
                  <tr key={metric} className="border-t border-line">
                    <td className="py-1">{metric}</td>
                    <td className="py-1 text-right tabular-nums">{value}</td>
                    <td className="py-1 text-right tabular-nums">{String(model.baseline[metric] ?? "—")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-muted">
              Trained on {model.split.train_rows.toLocaleString()} rows; tested on {model.split.test_rows.toLocaleString()} later rows (cutoff {model.split.cutoff.slice(0, 10)}).
              Baseline: {String(model.baseline.rule ?? "—")}.
            </p>
          </Panel>
        ))}
      </div>
    </>
  );
}

import { useState, type FormEvent } from "react";
import { Button, Field, inputClass, Notice, PageHeader, Panel, StatusBadge } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { useInbound } from "../lib/queries";

const SAMPLE = `ISA*00*          *00*          *ZZ*GCFOODS        *ZZ*LSKGLOBAL      *261220*0900*U*00401*000001010*0*P*>~
GS*PO*GCFOODS*LSKGLOBAL*20261220*0900*000001010*X*004010~
ST*850*000001010~
BEG*00*SA*PO-SAMPLE-1**20261220~
DTM*002*20261229~
N1*BY*GULF COAST FOODS*92*GCFOODS~
PO1*1*100*EA*30.00**VP*SUGAR-IND-50~
SE*6*000001010~
GE*1*000001010~
IEA*1*000001010~`;

export function InboundPage() {
  const [raw, setRaw] = useState("");
  const upload = useInbound();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    upload.mutate(raw.trim());
  }

  return (
    <>
      <PageHeader title="Receive an X12 interchange">
        Paste one interchange. It is parsed, validated, checked for duplicates, recorded once, and acknowledged with a 997. Validated purchase orders then appear in the purchase order list.
      </PageHeader>
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Panel title="Interchange (raw X12)">
            <form onSubmit={submit} className="space-y-3">
              <Field label="X12 text" hint="Segments end with ~. The sample is a valid purchase order for Gulf Coast Foods (fictional).">
                <textarea aria-label="X12 interchange" className={`${inputClass} min-h-72 w-full font-mono text-xs`} required value={raw} onChange={(e) => setRaw(e.target.value)} />
              </Field>
              <div className="flex flex-wrap gap-2">
                <Button type="button" variant="secondary" onClick={() => setRaw(SAMPLE)}>Load sample purchase order</Button>
                <Button type="submit" disabled={upload.isPending || raw.trim().length < 106}>Receive interchange</Button>
              </div>
            </form>
          </Panel>
        </div>
        <div className="space-y-4">
          {upload.error && <Notice tone="error">{upload.error instanceof ApiError ? upload.error.message : "The interchange could not be received."}</Notice>}
          {upload.data && (
            <Panel title="Results">
              <ul className="space-y-2 text-sm">
                {upload.data.results.map((result, index) => (
                  <li key={index} className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{result.doc_type}</span> <span>{result.id}</span> <StatusBadge value={result.status} />
                    {result.error_code && <span className="text-red-600">{result.error_code}</span>}
                  </li>
                ))}
              </ul>
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}

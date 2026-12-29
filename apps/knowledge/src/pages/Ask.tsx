import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { Button, inputClass, Notice, PageHeader, Panel } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { useSearch } from "../lib/queries";

/** Excerpts come from the server's highlighter, which wraps matched words in <b> tags. Only <b> is kept. */
function Excerpt({ html }: { html: string }) {
  const parts = html.split(/(<b>.*?<\/b>)/g);
  return (
    <p className="mt-1 text-sm text-muted">
      {parts.map((part, index) =>
        part.startsWith("<b>") ? <mark key={index} className="rounded bg-surface-2 px-0.5 text-ink">{part.slice(3, -4)}</mark> : <span key={index}>{part.replace(/<\/?[a-z][^>]*>/gi, "")}</span>,
      )}
    </p>
  );
}

export function AskPage() {
  const [text, setText] = useState("");
  const [submitted, setSubmitted] = useState("");
  const search = useSearch();
  const results = search.data?.results ?? [];

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = text.trim();
    setSubmitted(query);
    search.mutate(query);
  }

  return (
    <>
      <PageHeader title="Search the library">
        Keyword search over published documents your role may read. Each result shows its citation and the matching passage.
      </PageHeader>
      <form onSubmit={submit} className="mb-4 flex flex-wrap gap-3">
        <input
          aria-label="Search terms"
          className={`${inputClass} min-w-72 flex-1`}
          placeholder="For example: delivery compensation approval"
          minLength={2}
          maxLength={300}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <Button type="submit" disabled={text.trim().length < 2 || search.isPending}>Search</Button>
      </form>

      {search.error && <Notice tone="error">{search.error instanceof ApiError ? search.error.message : "The search could not be completed."}</Notice>}

      {results.length > 0 && (
        <Panel title={`Results for "${submitted}"`}>
          <ul className="space-y-4">
            {results.map((result) => (
              <li key={result.citation} className="border-b border-line pb-3 last:border-0">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Link className="font-medium underline" to={`/library/${encodeURIComponent(result.document_id)}`}>{result.title}</Link>
                  <span className="text-muted">{result.citation}</span>
                  <span className="text-muted">relevance {result.score.toFixed(3)}</span>
                </div>
                <Excerpt html={result.excerpt} />
              </li>
            ))}
          </ul>
        </Panel>
      )}
      {submitted && search.isSuccess && results.length === 0 && (
        <Notice tone="info">No published document you can read matches these words. Try different words, or check the library.</Notice>
      )}
    </>
  );
}

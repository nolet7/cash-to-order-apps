import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { Button, inputClass, Notice, PageHeader, Panel } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { useAsk, useSearch } from "../lib/queries";
import type { Answer, SearchResult } from "../lib/types";

export function AskPage() {
  const [question, setQuestion] = useState("");
  const [submitted, setSubmitted] = useState("");
  const ask = useAsk();
  const search = useSearch();
  const answer: Answer | undefined = ask.data;
  const passages: SearchResult[] = search.data?.results ?? [];
  const error = ask.error ?? search.error;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = question.trim();
    setSubmitted(text);
    ask.mutate(text);
    search.mutate(text);
  }

  return (
    <>
      <PageHeader title="Ask the library">
        Answers come only from documents your role may read. Every answer shows the passage and its citation. Nothing is generated.
      </PageHeader>
      <form onSubmit={submit} className="mb-4 flex flex-wrap gap-3">
        <input
          aria-label="Question"
          className={`${inputClass} min-w-72 flex-1`}
          placeholder="For example: how is delivery compensation approved?"
          minLength={2}
          maxLength={1000}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <Button type="submit" disabled={question.trim().length < 2 || ask.isPending}>Ask</Button>
      </form>

      {error && <Notice tone="error">{error instanceof ApiError ? error.message : "The question could not be answered."}</Notice>}

      {ask.isSuccess && submitted && (
        <Panel title="Answer">
          {answer?.answer ? (
            <>
              <p className="whitespace-pre-line text-sm leading-6">{answer.answer}</p>
              <p className="mt-3 text-xs text-muted">Method: extractive passage ranking. Citation: {answer.citations[0]?.citation}</p>
            </>
          ) : (
            <p className="text-sm text-muted">{answer?.message}</p>
          )}
        </Panel>
      )}

      {passages.length > 0 && (
        <Panel title="Sources you can read" className="mt-4">
          <ul className="space-y-4">
            {passages.map((passage) => (
              <li key={passage.citation} className="border-b border-line pb-3 last:border-0">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Link className="font-medium underline" to={`/library/${encodeURIComponent(passage.document_id)}`}>{passage.title}</Link>
                  <span className="text-muted">{passage.citation}</span>
                  <span className="text-muted">score {passage.score.toFixed(2)}</span>
                </div>
                <p className="mt-1 text-sm text-muted">{passage.excerpt}</p>
              </li>
            ))}
          </ul>
        </Panel>
      )}
      {submitted && search.isSuccess && passages.length === 0 && (
        <Notice tone="info">No document you can read matches this question. Try different words, or check the library for the right procedure.</Notice>
      )}
    </>
  );
}

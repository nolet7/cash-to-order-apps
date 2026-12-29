import { useState, type FormEvent } from "react";
import type { PolicyHit, PolicyResponse, Role } from "../types";
import { Card, Section } from "../components/ui";

const ROLE_NAMES: Record<Role, string> = {
  customer_service: "customer service",
  commercial_manager: "commercial manager",
  operations: "operations",
};

interface PoliciesViewProps {
  signedInRole: Role;
  onSearch: (query: string) => Promise<PolicyResponse | null>;
}

export function PoliciesView({ signedInRole, onSearch }: PoliciesViewProps) {
  const [query, setQuery] = useState("delivery delay compensation");
  const [hits, setHits] = useState<PolicyHit[] | null>(null);
  const [searching, setSearching] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSearching(true);
    const response = await onSearch(query);
    if (response) {
      setHits(response.results);
    }
    setSearching(false);
  }

  return (
    <>
      <Section title="Enterprise knowledge" hint="SharePoint-like policy library" />
      <Card title="Role-scoped policy search">
        <p className="muted small">
          Results are filtered to your signed-in role ({ROLE_NAMES[signedInRole]}). Lexical search only, not vector retrieval.
        </p>
        <form className="formrow" onSubmit={submit}>
          <input
            name="query"
            required
            minLength={2}
            maxLength={1000}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Policy search query"
          />
          <button type="submit" disabled={searching}>{searching ? "Searching…" : "Search policy"}</button>
        </form>
      </Card>

      {hits === null ? (
        <p className="muted top-gap">Run a policy search to retrieve grounded reference material.</p>
      ) : hits.length === 0 ? (
        <p className="muted top-gap">No policies matched this query for your role.</p>
      ) : (
        <>
          <Section title="Retrieved policies" />
          {hits.map((hit) => (
            <Card key={hit.document_id} title={`${hit.title} · ${hit.version}`}>
              <p className="muted">{hit.excerpt}</p>
              <p className="small citation">Citation: {hit.citation}</p>
            </Card>
          ))}
        </>
      )}
    </>
  );
}

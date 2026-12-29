import { useSearchParams } from "react-router";
import type { ListState } from "./types";

function parseDirection(value: string | null): "asc" | "desc" | undefined {
  if (value === "asc" || value === "desc") return value;
  return undefined;
}

/**
 * List state lives in the URL, so a filtered, sorted page can be bookmarked and shared.
 * Any change other than paging resets to page 1.
 */
export function useListState(defaultSort: string, defaultDirection: "asc" | "desc" = "asc") {
  const [params, setParams] = useSearchParams();
  const state: ListState = {
    page: Math.max(1, Number(params.get("page")) || 1),
    page_size: [10, 25, 50, 100].includes(Number(params.get("page_size"))) ? Number(params.get("page_size")) : 25,
    sort: params.get("sort") ?? defaultSort,
    direction: parseDirection(params.get("direction")) ?? defaultDirection,
    q: params.get("q") ?? "",
  };

  function update(patch: Record<string, string | number | undefined>) {
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        for (const [key, value] of Object.entries(patch)) {
          if (value === undefined || value === "") next.delete(key);
          else next.set(key, String(value));
        }
        if (!("page" in patch)) next.delete("page");
        return next;
      },
      { replace: true },
    );
  }

  return { state, update, raw: params };
}

/*
 * Stand-in for the backend's ranking (`src/shared/search.py`'s `rank_matches`), so the
 * top-nav search box ranks fixture results the same way it ranks real ones. The backend
 * is the source of truth; this file is deleted once fixture mode can call it too.
 */

const FUZZY_THRESHOLD = 0.6;

export interface SearchCandidate<T> {
  item: T;
  /** Every piece of text this item can be found by. */
  fields: readonly string[];
}

// Levenshtein-based similarity ratio, same shape as Python's difflib `SequenceMatcher.ratio()`
// (2 * matches / (len(a) + len(b))) via edit distance: close enough for short ids/names,
// and avoids pulling in a diff library for one small scoring function. The `?? 0`/`?? i`
// fallbacks below never actually trigger (every index stays within `distances`' fixed
// length) — they only satisfy `noUncheckedIndexedAccess`.
function similarityRatio(a: string, b: string): number {
  if (a === b) return 1;
  if (!a.length || !b.length) return 0;
  const distances: number[] = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    let previous = distances[0] ?? 0;
    distances[0] = i;
    for (let j = 1; j <= b.length; j++) {
      const temp = distances[j] ?? 0;
      const diagonal = previous;
      const up = distances[j] ?? 0;
      const left = distances[j - 1] ?? 0;
      distances[j] = a[i - 1] === b[j - 1] ? diagonal : 1 + Math.min(diagonal, up, left);
      previous = temp;
    }
  }
  const editDistance = distances[b.length] ?? 0;
  return (a.length + b.length - editDistance) / (a.length + b.length);
}

function fieldScore(query: string, field: string): number {
  const f = field.trim().toLowerCase();
  if (!f) return 0;
  if (f === query) return 100;
  if (f.startsWith(query)) return 90;
  if (f.includes(query)) return 70;
  const ratio = similarityRatio(query, f);
  return ratio >= FUZZY_THRESHOLD ? ratio * 55 : 0;
}

/** The candidates whose best-matching field scores above zero, highest first. Ties keep
 * `candidates`' own order. A blank query matches nothing. */
export function rankMatches<T>(query: string, candidates: SearchCandidate<T>[], limit = 20): T[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  return candidates
    .map((c) => ({ item: c.item, score: Math.max(0, ...c.fields.map((f) => fieldScore(q, f))) }))
    .filter((c) => c.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, limit)
    .map((c) => c.item);
}

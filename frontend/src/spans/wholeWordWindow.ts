/** Max codepoints to expand outward to a word boundary, matching `domain/reanchor.py:_whole_word_window`. */
const WORD_BOUNDARY_LIMIT = 32;
const isSpace = (char: string) => /\s/.test(char);

/** Extend [left, right) to nearby token edges, without unbounded scans of unbroken text. */
export function wholeWordWindow(points: readonly string[], left: number, right: number): [number, number] {
  let start = left, end = right;
  while (start > 0 && start < points.length && !(isSpace(points[start - 1]) || isSpace(points[start]))) {
    if (left - start === WORD_BOUNDARY_LIMIT) { start = left; break; }
    start -= 1;
  }
  while (end > 0 && end < points.length && !(isSpace(points[end - 1]) || isSpace(points[end]))) {
    if (end - right === WORD_BOUNDARY_LIMIT) { end = right; break; }
    end += 1;
  }
  return [start, end];
}

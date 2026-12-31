// Regenerates the backend coding-lab catalog and frontend fallback details
// from the frontend seed data plus the curated enrichment table.
// Usage: node scripts/sync-coding-lab-catalog.mjs
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(root, 'apps', 'web', 'package.json'));
const ts = require('typescript');

const sourcePath = path.join(root, 'apps', 'web', 'app', 'codingLabProblems.ts');
const enrichmentPath = path.join(root, 'scripts', 'coding-lab-enrichment.json');
const targetPath = path.join(root, 'apps', 'api', 'app', 'data', 'coding_lab_problems.json');
const frontendDetailsPath = path.join(root, 'apps', 'web', 'app', 'codingLabDetails.ts');

const source = fs.readFileSync(sourcePath, 'utf8');
const transpiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2020,
  },
}).outputText;

const moduleRef = { exports: {} };
new Function('exports', 'module', 'require', transpiled)(moduleRef.exports, moduleRef, require);
const problems = moduleRef.exports.CODING_LAB_PROBLEMS;
if (!Array.isArray(problems) || problems.length !== 100) {
  throw new Error(`Expected 100 coding lab problems, found ${problems?.length}`);
}

const enrichment = JSON.parse(fs.readFileSync(enrichmentPath, 'utf8'));

const TOPIC_TAGS = {
  Arrays: ['Array'],
  Strings: ['String'],
  'Hash maps': ['Hash table'],
  Stacks: ['Stack'],
  'Linked lists': ['Linked list'],
  Trees: ['Binary tree'],
  'Binary search': ['Binary search'],
  Graphs: ['Graph'],
  Greedy: ['Greedy'],
  'Dynamic programming': ['Dynamic programming'],
};

const TOPIC_EDGE_CASES = {
  Arrays: ['Empty array', 'Single element', 'Duplicate values', 'Negative numbers'],
  Strings: ['Empty string', 'Single character', 'Repeated characters', 'Whitespace-only input'],
  'Hash maps': ['Empty input', 'All values distinct', 'Repeated values', 'Negative numbers or zero'],
  Stacks: ['Empty input', 'Single element', 'Already balanced or fully cancelling input', 'Nested or interleaved patterns'],
  'Linked lists': ['Empty list', 'One node', 'Even and odd lengths', 'Removal or rotation at the head and tail'],
  Trees: ['Empty tree', 'Single node', 'Left-skewed and right-skewed trees', 'Nodes with one missing child'],
  'Binary search': ['Target below the first value', 'Target above the last value', 'Single element', 'Duplicate values where relevant'],
  Graphs: ['Disconnected graphs', 'Isolated nodes', 'Cycles', 'Grids with blocked or empty regions'],
  Greedy: ['Empty input where allowed', 'Single interval or element', 'Touching or zero-length intervals', 'All values equal'],
  'Dynamic programming': ['Empty or zero-size input', 'Base cases (0 or 1)', 'Unreachable targets', 'Smallest and largest valid inputs'],
};

const TAG_RULES = [
  [/hash map|frequency map|value-to-index map|set\b|map keyed|dictionary/i, 'Hash table'],
  [/two pointer|both ends|symmetric positions/i, 'Two pointers'],
  [/sliding window|window/i, 'Sliding window'],
  [/monotonic|stack/i, 'Stack'],
  [/queue|breadth-first|BFS|level-order|level by level/i, 'Breadth-first search'],
  [/depth-first|DFS|recurs/i, 'Depth-first search'],
  [/binary search|binary-search|lower-bound/i, 'Binary search'],
  [/sort/i, 'Sorting'],
  [/dynamic programming|\bDP\b|rolling/i, 'Dynamic programming'],
  [/greed/i, 'Greedy'],
  [/prefix/i, 'Prefix sum'],
  [/heap/i, 'Heap'],
  [/tree|node/i, 'Tree'],
  [/graph|edge/i, 'Graph'],
];

function parameterNames(problem) {
  return problem.parameters.split(',').map((item) => item.trim()).filter(Boolean);
}

function buildConstraints(problem, params) {
  const topic = problem.topic;
  const list = [];
  const has = (...names) => names.some((name) => params.includes(name));
  if (has('grid', 'matrix', 'image')) {
    list.push('Grid and matrix dimensions are at most 200 x 200 with equal-length rows.');
  }
  if (has('levelOrder')) {
    list.push('`levelOrder` is a level-order serialization of a binary tree with `null` for missing children; an empty list is an empty tree.');
  }
  if (topic === 'Linked lists') {
    list.push('Linked lists are represented by arrays of node values in head-to-tail order; an empty array is an empty list.');
  }
  if (has('intervals')) {
    list.push('Each interval is a pair [start, end] with start <= end; intervals are half-open.');
  }
  if (has('edges', 'prerequisites')) {
    list.push('Node labels are integers from 0 to count - 1; every edge references valid nodes.');
  }
  if (topic === 'Strings' || (topic === 'Dynamic programming' && has('first', 'second'))) {
    list.push('String inputs use ASCII characters and have length at most 2000.');
  }
  if (topic === 'Arrays' || topic === 'Hash maps' || topic === 'Stacks' || topic === 'Greedy') {
    if (has('nums', 'prices', 'heights', 'temperatures', 'jumps', 'values', 'digits', 'coins', 'piles', 'greed', 'cookies', 'gas', 'cost', 'asteroids', 'tokens', 'words')) {
      list.push('Array lengths are at most 100000 when a linear or O(n log n) solution is expected.');
    }
  }
  if (topic === 'Trees') {
    list.push('Tree node counts are at most 10000; `null` placeholders are not nodes.');
  }
  if (topic === 'Graphs') {
    list.push('Graph and grid sizes are bounded so that an O(cells) or O(V + E) traversal fits comfortably.');
  }
  if (topic === 'Dynamic programming') {
    list.push('Input sizes are chosen so the intended dynamic program fits within the time limit.');
  }
  list.push('All numeric values fit in signed 32-bit integers unless an example implies larger intermediate results.');
  return Array.from(new Set(list)).slice(0, 5);
}

function buildTags(problem, enrichmentRow) {
  const haystack = `${problem.prompt} ${problem.hint} ${enrichmentRow.hint2} ${enrichmentRow.hint3} ${enrichmentRow.approach}`;
  const tags = [...(TOPIC_TAGS[problem.topic] || [problem.topic])];
  for (const [pattern, tag] of TAG_RULES) {
    if (pattern.test(haystack) && !tags.includes(tag)) tags.push(tag);
  }
  return tags.slice(0, 5);
}

const rows = problems.map((problem, index) => {
  const extra = enrichment[problem.id];
  if (!extra) throw new Error(`Missing enrichment for ${problem.id}`);
  for (const field of ['time', 'space', 'hint2', 'hint3', 'approach']) {
    if (!extra[field] || typeof extra[field] !== 'string') {
      throw new Error(`Missing enrichment field ${field} for ${problem.id}`);
    }
  }
  const params = parameterNames(problem);
  const examples = problem.tests.slice(0, 2);
  return {
    id: problem.id,
    number: index + 1,
    title: problem.title,
    topic: problem.topic,
    difficulty: problem.difficulty,
    function_name: problem.functionName,
    parameters: problem.parameters,
    prompt: problem.prompt,
    hints: [problem.hint, extra.hint2, extra.hint3],
    examples,
    tests: problem.tests,
    details: {
      approach: extra.approach,
      time_complexity: extra.time,
      space_complexity: extra.space,
      tags: buildTags(problem, extra),
      constraints: buildConstraints(problem, params),
      edge_cases: TOPIC_EDGE_CASES[problem.topic] || ['Empty input', 'Single element', 'Boundary values'],
    },
  };
});

fs.mkdirSync(path.dirname(targetPath), { recursive: true });
fs.writeFileSync(targetPath, `${JSON.stringify(rows, null, 2)}\n`, 'utf8');

const frontendDetails = Object.fromEntries(rows.map((row) => [row.id, {
  hints: row.hints,
  examples: row.examples,
  details: row.details,
}]));
const frontendSource = `// Generated by scripts/sync-coding-lab-catalog.mjs. Do not edit by hand.\n` +
  `export type CodingLabProblemDetails = {\n` +
  `  approach: string;\n` +
  `  time_complexity: string;\n` +
  `  space_complexity: string;\n` +
  `  tags: string[];\n` +
  `  constraints: string[];\n` +
  `  edge_cases: string[];\n` +
  `};\n\n` +
  `export type CodingLabFallbackDetail = {\n` +
  `  hints: string[];\n` +
  `  examples: { args: unknown[]; expected: unknown }[];\n` +
  `  details: CodingLabProblemDetails;\n` +
  `};\n\n` +
  `export const CODING_LAB_DETAILS: Record<string, CodingLabFallbackDetail> = ${JSON.stringify(frontendDetails, null, 2)};\n`;
fs.writeFileSync(frontendDetailsPath, frontendSource, 'utf8');

console.log(`Wrote ${rows.length} enriched coding lab problems to ${path.relative(root, targetPath)}`);
console.log(`Wrote frontend fallback details to ${path.relative(root, frontendDetailsPath)}`);

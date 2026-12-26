// Combined verification for docs/plans/timeless-selectors.
//
// Usage:
//   node verification/verify.mjs source/Timeless.css Timeless.safe.css --json verification/safe.json
//   node verification/verify.mjs source/Timeless.css Timeless.css --map-hooks --json verification/hooks.json
//   add --order to print the LCS movement report.
//
// The script parses both files with PostCSS and flattens native nesting with
// postcss-nesting (the browser nesting rules: & = :is(parent)). It compares
// every resolved rule after expanding :is() and :has() argument lists into
// atomic union branches, and after canonicalizing compound order (tag first,
// pseudo-element last; simple selectors in a compound are commutative).
// Specificity is computed on the resolved selector before expansion, so :is()
// and :has() keep their maximum-argument specificity. --map-hooks maps the four
// old large-hoverbox :is() lists in the before file to the two new hook classes
// so the final hook CSS can be compared with the original CSS.
//
// Exit status 0 means all semantic checks passed.
import fs from 'node:fs';
import { createRequire } from 'node:module';
import postcss from 'postcss';
import nesting from 'postcss-nesting';
import selectorParser from 'postcss-selector-parser';

const require = createRequire(import.meta.url);
const specificity = require('specificity');

const args = process.argv.slice(2);
const files = [];
let mapHooks = false, jsonOut = null, orderReport = false;
for (let i = 0; i < args.length; i++) {
  if (args[i] === '--map-hooks') mapHooks = true;
  else if (args[i] === '--order') orderReport = true;
  else if (args[i] === '--json') { jsonOut = args[++i]; }
  else files.push(args[i]);
}
if (files.length !== 2) {
  console.error('usage: node verify.mjs <original.css> <new.css> [--map-hooks] [--json out.json]');
  process.exit(2);
}

// ---------- text normalization ----------
function normSel(sel) {
  const parts = sel.split(/('(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*")/g);
  for (let i = 0; i < parts.length; i += 2) {
    let x = parts[i];
    x = x.replace(/\s+/g, ' ');
    x = x.replace(/\(\s+/g, '(').replace(/\s+\)/g, ')');
    x = x.replace(/\[\s+/g, '[').replace(/\s+\]/g, ']');
    x = x.replace(/\s*,\s*/g, ',');
    x = x.replace(/\s*>\s*/g, '>');
    x = x.replace(/\s*\+\s*/g, '+');
    x = x.replace(/\s+~\s+/g, '~');
    parts[i] = x;
  }
  return parts.join('').trim();
}

function splitTopLevel(sel) {
  let depth = 0, quote = null, cur = '', out = [];
  for (let i = 0; i < sel.length; i++) {
    const c = sel[i];
    if (quote) {
      cur += c;
      if (c === quote && sel[i - 1] !== '\\') quote = null;
      continue;
    }
    if (c === "'" || c === '"') { quote = c; cur += c; continue; }
    if (c === '(' || c === '[') depth++;
    else if (c === ')' || c === ']') depth--;
    if (c === ',' && depth === 0) { out.push(cur.trim()); cur = ''; }
    else cur += c;
  }
  if (cur.trim() !== '') out.push(cur.trim());
  return out;
}

// ---------- selector union expansion (:is and :has lists) ----------
function findFirstIs(node, insideNot = false) {
  if (!node.nodes) return null;
  for (const n of node.nodes) {
    if (n.type === 'pseudo') {
      const isNot = n.value === ':not';
      if (n.value === ':is' && !insideNot) return n;
      for (const sub of n.nodes || []) {
        if (sub.type === 'selector') {
          const found = findFirstIs(sub, insideNot || isNot);
          if (found) return found;
        }
      }
    }
  }
  return null;
}

function findMultiHas(node, insideNot = false) {
  if (!node.nodes) return null;
  for (const n of node.nodes) {
    if (n.type === 'pseudo') {
      const isNot = n.value === ':not';
      if (n.value === ':has' && !insideNot && n.nodes && n.nodes.length > 1) return n;
      for (const sub of n.nodes || []) {
        if (sub.type === 'selector') {
          const found = findMultiHas(sub, insideNot || isNot);
          if (found) return found;
        }
      }
    }
  }
  return null;
}

function rankNode(n) {
  if (n.type === 'tag' || n.type === 'universal') return 0;
  if (n.type === 'pseudo') return n.value.startsWith('::') ? 3 : 2;
  return 1; // id, class, attribute, other simple selectors
}

function reorderCompound(nodes) {
  const clean = nodes.map((n) => n.clone());
  for (const n of clean) {
    if (n.spaces) { n.spaces.before = ''; n.spaces.after = ''; }
  }
  // stable sort by category; compounds are commutative except tag first, pseudo-element last.
  const decorated = clean.map((n, i) => ({ n, i, r: rankNode(n) }));
  decorated.sort((a, b) => (a.r - b.r) || (a.i - b.i));
  const types = decorated.filter((x) => x.n.type === 'tag' || x.n.type === 'universal');
  if (types.length > 1) throw new Error('compound merge produced two type selectors: ' + clean.map((n) => n.toString()).join(' '));
  return decorated.map((x) => x.n);
}

function replacePseudo(node, pseudo, argSelector) {
  // pseudo.parent is a selector node. Replace the whole compound containing pseudo.
  const par = pseudo.parent;
  const idx = par.nodes.indexOf(pseudo);
  if (idx < 0) throw new Error('pseudo parent mismatch');
  let start = idx;
  while (start > 0 && par.nodes[start - 1].type !== 'combinator') start--;
  let end = idx + 1;
  while (end < par.nodes.length && par.nodes[end].type !== 'combinator') end++;
  const preceding = par.nodes.slice(start, idx);
  const following = par.nodes.slice(idx + 1, end);
  const argNodes = argSelector.nodes.map((n) => n.clone());
  let lastComb = -1;
  for (let i = 0; i < argNodes.length; i++) if (argNodes[i].type === 'combinator') lastComb = i;
  const prefix = argNodes.slice(0, lastComb + 1).map((n) => {
    if (n.spaces) { n.spaces.before = ''; n.spaces.after = ''; }
    return n;
  });
  const tail = argNodes.slice(lastComb + 1);
  const merged = reorderCompound([...preceding, ...tail, ...following]);
  par.nodes.splice(start, end - start, ...prefix, ...merged);
  // Fix parent pointers for inserted nodes.
  for (const n of par.nodes) n.parent = par;
}


// Canonical compound ordering: matching is commutative inside a compound
// (tag/universal first, pseudo-elements last), so sort simple selectors by class
// for comparison across semantically equal forms.
function canonicalizeCompounds(selNode) {
  for (const n of selNode.nodes || []) {
    if (n.type === 'pseudo' && n.nodes && (n.value === ':is' || n.value === ':not' || n.value === ':has' || n.value === ':where')) {
      for (const sub of n.nodes) if (sub.type === 'selector') canonicalizeCompounds(sub);
    }
  }
  const nodes = selNode.nodes;
  if (!nodes || !nodes.length) return;
  let start = 0;
  for (let i = 0; i <= nodes.length; i++) {
    if (i === nodes.length || nodes[i].type === 'combinator') {
      const seg = nodes.slice(start, i).map((n, j) => ({ n, j, r: rankNode(n), s: normSel(n.toString().replace(/\s+/g, ' ')) }));
      seg.sort((a, b) => (a.r - b.r) || (a.s < b.s ? -1 : a.s > b.s ? 1 : 0) || (a.j - b.j));
      for (let k = 0; k < seg.length; k++) nodes[start + k] = seg[k].n;
      start = i + 1;
    }
  }
  for (const n of nodes) n.parent = selNode;
}

function stripSpaces(selNode) {
  for (const n of selNode.nodes || []) {
    if (n.spaces) { n.spaces.before = ''; n.spaces.after = ''; }
    if (n.type === 'pseudo' && n.nodes) {
      for (const s of n.nodes) if (s.type === 'selector') stripSpaces(s);
    }
  }
}

function expandIs(node) {
  const first = findFirstIs(node);
  if (!first) return [node];
  const argsSel = (first.nodes || []).filter((n) => n.type === 'selector');
  const out = [];
  for (const arg of argsSel) {
    const clone = node.clone();
    const p2 = findFirstIs(clone);
    replacePseudo(clone, p2, arg.clone());
    out.push(...expandIs(clone));
  }
  return out;
}

function splitHas(node) {
  const first = findMultiHas(node);
  if (!first) return [node];
  const argsSel = (first.nodes || []).filter((n) => n.type === 'selector');
  const out = [];
  for (const arg of argsSel) {
    const clone = node.clone();
    const p2 = findMultiHas(clone);
    while (p2.nodes.length) p2.nodes[0].remove();
    const a = arg.clone();
    a.parent = p2;
    p2.nodes.push(a);
    out.push(...splitHas(clone));
  }
  return out;
}

function expandSelector(sel) {
  let root;
  try {
    root = selectorParser().astSync(sel);
  } catch (e) {
    throw new Error('selector parse failed: ' + sel + ' :: ' + e.message);
  }
  if (!root.nodes || root.nodes.length !== 1) throw new Error('expected one selector: ' + sel);
  const expandedIs = expandIs(root.nodes[0].clone());
  const atoms = [];
  for (const selNode of expandedIs) {
    const parts = splitHas(selNode);
    for (const part of parts) {
      canonicalizeCompounds(part);
      stripSpaces(part);
      atoms.push(normSel(part.toString()));
    }
  }
  return atoms;
}

// ---------- context and hook mapping ----------
function splitTopAnd(s) {
  let depth = 0, quote = null, cur = '', out = [];
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (quote) {
      cur += c;
      if (c === quote && s[i - 1] !== '\\') quote = null;
      continue;
    }
    if (c === "'" || c === '"') { quote = c; cur += c; continue; }
    if (c === '(' || c === '[') depth++;
    else if (c === ')' || c === ']') depth--;
    if (depth === 0 && s.slice(i, i + 5) === ' and ') {
      out.push(cur.trim()); cur = ''; i += 4; continue;
    }
    cur += c;
  }
  out.push(cur.trim());
  return out.filter(Boolean);
}

function contextKey(rule) {
  const tokens = [];
  let p = rule.parent;
  while (p && p.type !== 'root') {
    if (p.type === 'atrule') {
      if (p.name === 'media') {
        const parts = splitTopAnd(normSel(p.params));
        for (const part of parts) tokens.push('media:' + part);
      } else {
        tokens.push('@' + p.name + ' ' + normSel(p.params));
      }
    }
    p = p.parent;
  }
  return tokens.sort().join('|');
}

let hookCount = 0;
function applyHookMap(sel) {
  let s = sel.replace(/\s+/g, ' ');
  s = s.replace(/:is\(\s*\.c-passive-hoverbox--large\s*,\s*\.c-item-hoverbox--large\s*,\s*\.c-skill-hoverbox--large\s*\)/g, () => { hookCount++; return '.p2w-hoverbox-large'; });
  s = s.replace(/:is\(\s*\.c-passive-hoverbox--large\s*,\s*\.c-item-hoverbox--large\s*\)/g, () => { hookCount++; return '.p2w-hoverbox-large-ip'; });
  return s;
}

// ---------- flatten & collect ----------
async function analyze(file, doMap) {
  const css = fs.readFileSync(file, 'utf8');
  hookCount = 0;
  const result = await postcss([nesting()]).process(css, { from: file });
  const root = result.root;
  const ruleBodies = [];
  const resolvedEntries = [];
  const atomEntries = [];
  let firstRuleIndex = 0;

  root.walkRules((rule) => {
    const decls = [];
    rule.each((n) => {
      if (n.type === 'decl') decls.push([n.prop, n.value, !!n.important]);
    });
    if (!decls.length) return;
    const ctx = contextKey(rule);
    const declsKey = JSON.stringify(decls);
    ruleBodies.push({ ctx, declsKey, selectors: [] });
    const body = ruleBodies[ruleBodies.length - 1];
    for (const rawIn of splitTopLevel(rule.selector)) {
      let raw = rawIn;
      if (doMap) raw = applyHookMap(raw);
      const rawNorm = normSel(raw);
      const sp = specificity.calculate(rawNorm);
      const spec = `${sp.A},${sp.B},${sp.C}`;
      const atoms = expandSelector(rawNorm);
      body.selectors.push(rawNorm);
      const entry = { ctx, resolved: rawNorm, specificity: spec, declsKey, atoms, order: resolvedEntries.length };
      resolvedEntries.push(entry);
      for (const atom of atoms) {
        atomEntries.push({ ctx, atom, specificity: spec, declsKey, declCount: decls.length, resolvedOrder: entry.order });
      }
    }
  });

  return {
    file, cssChars: css.length, cssBytes: Buffer.byteLength(css), lines: css.split('\n').length - (css.endsWith('\n') ? 1 : 0),
    hookCount, root, ruleBodies, resolvedEntries, atomEntries,
  };
}

function countMap(arr) {
  const m = new Map();
  for (const k of arr) m.set(k, (m.get(k) || 0) + 1);
  return m;
}
function compareCounts(before, after) {
  const a = countMap(before), b = countMap(after);
  const missing = [], added = [], changed = [];
  for (const k of new Set([...a.keys(), ...b.keys()])) {
    const ca = a.get(k) || 0, cb = b.get(k) || 0;
    if (ca === cb) continue;
    changed.push({ k, before: ca, after: cb });
    if (ca > cb) missing.push({ k, deficit: ca - cb, before: ca, after: cb });
    if (cb > ca) added.push({ k, surplus: cb - ca, before: ca, after: cb });
  }
  return { equal: changed.length === 0, changed, missing, added };
}

function declStrings(e) { return JSON.parse(e.declsKey).map(([p, v, i]) => `${p}:${v}${i ? '!important' : ''}`); }

const [origFile, newFile] = files;
const before = await analyze(origFile, mapHooks);
const after = await analyze(newFile, false);

const atomKeysBefore = before.atomEntries.map((e) => JSON.stringify([e.ctx, e.atom, e.specificity, e.declsKey]));
const atomKeysAfter = after.atomEntries.map((e) => JSON.stringify([e.ctx, e.atom, e.specificity, e.declsKey]));
const atomCmp = compareCounts(atomKeysBefore, atomKeysAfter);

const selOnlyBefore = before.atomEntries.map((e) => JSON.stringify([e.ctx, e.atom, e.specificity]));
const selOnlyAfter = after.atomEntries.map((e) => JSON.stringify([e.ctx, e.atom, e.specificity]));
const selOnlyCmp = compareCounts(selOnlyBefore, selOnlyAfter);

const ctxDeclBefore = before.atomEntries.map((e) => JSON.stringify([e.ctx, e.declsKey]));
const ctxDeclAfter = after.atomEntries.map((e) => JSON.stringify([e.ctx, e.declsKey]));
const ctxDeclCmp = compareCounts(ctxDeclBefore, ctxDeclAfter);

const ruleBodyBefore = before.ruleBodies.map((r) => JSON.stringify([r.ctx, r.declsKey]));
const ruleBodyAfter = after.ruleBodies.map((r) => JSON.stringify([r.ctx, r.declsKey]));
const ruleBodyCmp = compareCounts(ruleBodyBefore, ruleBodyAfter);

// Unique declaration strings and total per-atom declaration count.
const uniqDeclsBefore = new Set(before.resolvedEntries.flatMap(declStrings));
const uniqDeclsAfter = new Set(after.resolvedEntries.flatMap(declStrings));
const declsMissing = [...uniqDeclsBefore].filter((d) => !uniqDeclsAfter.has(d));
const declsAdded = [...uniqDeclsAfter].filter((d) => !uniqDeclsBefore.has(d));
const totalDeclItemsBefore = before.atomEntries.reduce((s, e) => s + e.declCount, 0);
const totalDeclItemsAfter = after.atomEntries.reduce((s, e) => s + e.declCount, 0);
const ruleDeclItemsBefore = before.ruleBodies.reduce((s, r) => s + JSON.parse(r.declsKey).length, 0);
const ruleDeclItemsAfter = after.ruleBodies.reduce((s, r) => s + JSON.parse(r.declsKey).length, 0);

// Ordered rule-body comparison and first mismatch.
let firstOrderDiff = -1;
for (let i = 0; i < Math.max(ruleBodyBefore.length, ruleBodyAfter.length); i++) {
  if (ruleBodyBefore[i] !== ruleBodyAfter[i]) { firstOrderDiff = i; break; }
}
let orderedSelectorDiff = 0;
{
  const a = before.resolvedEntries.map((e) => e.ctx + ' :: ' + e.resolved);
  const b = after.resolvedEntries.map((e) => e.ctx + ' :: ' + e.resolved);
  // Count entries in one but not the other by multiset (resolved selector level).
  const ca = compareCounts(before.resolvedEntries.map((e) => JSON.stringify([e.ctx, e.resolved, e.specificity, e.declsKey])), after.resolvedEntries.map((e) => JSON.stringify([e.ctx, e.resolved, e.specificity, e.declsKey])));
  orderedSelectorDiff = ca.missing.length + ca.added.length;
}

const out = {
  mode: mapHooks ? 'hooks+original-to-new' : 'direct',
  files: { before: origFile, after: newFile },
  parse: 'OK (postcss 8 + postcss-nesting 14)',
  css: {
    before: { chars: before.cssChars, bytes: before.cssBytes, lines: before.lines },
    after: { chars: after.cssChars, bytes: after.cssBytes, lines: after.lines },
  },
  hookReplacementsInBefore: before.hookCount,
  counts: {
    ruleBodies: { before: before.ruleBodies.length, after: after.ruleBodies.length },
    resolvedSelectorEntries: { before: before.resolvedEntries.length, after: after.resolvedEntries.length },
    expandedAtomicSelectors: { before: before.atomEntries.length, after: after.atomEntries.length },
    declarationItemsPerRuleBody: { before: ruleDeclItemsBefore, after: ruleDeclItemsAfter },
    declarationItemsPerAtomicSelector: { before: totalDeclItemsBefore, after: totalDeclItemsAfter },
    uniqueDeclarations: { before: uniqDeclsBefore.size, after: uniqDeclsAfter.size },
  },
  checks: {
    atomicSelectorDeclarations: atomCmp,
    atomicSelectorsAndSpecificity: selOnlyCmp,
    contextAndDeclarationsPerAtom: ctxDeclCmp,
    contextAndDeclarationsPerRuleBody: ruleBodyCmp,
    uniqueDeclarationStrings: { missing: declsMissing, added: declsAdded, equal: declsMissing.length === 0 && declsAdded.length === 0 },
    resolvedSelectorMultisetDiffCount: orderedSelectorDiff,
    firstRuleBodyOrderDiffIndex: firstOrderDiff,
  },
};

const concise = {
  ...out,
  checks: {
    ...out.checks,
    atomicSelectorDeclarations: { equal: atomCmp.equal, changedCount: atomCmp.changed.length, deficitCount: atomCmp.missing.length, surplusCount: atomCmp.added.length },
    atomicSelectorsAndSpecificity: { equal: selOnlyCmp.equal, changedCount: selOnlyCmp.changed.length, deficitCount: selOnlyCmp.missing.length, surplusCount: selOnlyCmp.added.length },
    contextAndDeclarationsPerAtom: { equal: ctxDeclCmp.equal, changedCount: ctxDeclCmp.changed.length, deficitCount: ctxDeclCmp.missing.length, surplusCount: ctxDeclCmp.added.length },
    contextAndDeclarationsPerRuleBody: { equal: ruleBodyCmp.equal, changedCount: ruleBodyCmp.changed.length, deficitCount: ruleBodyCmp.missing.length, surplusCount: ruleBodyCmp.added.length },
  },
};
console.log(JSON.stringify(concise, null, 2));

const detailLimit = (list) => list.slice(0, 25).map((x) => ({ ...x, k: x.k.length > 500 ? x.k.slice(0, 500) + '…' : x.k }));
if (!atomCmp.equal || !selOnlyCmp.equal || !ctxDeclCmp.equal || !declsMissing.length === false) {
  // print compact diffs
}
if (!atomCmp.equal) {
  console.log('\nATOM DIFFS (first 25 missing):');
  for (const d of detailLimit(atomCmp.missing)) console.log(' - deficit', d.deficit, d.k);
  console.log('ATOM DIFFS (first 25 added):');
  for (const d of detailLimit(atomCmp.added)) console.log(' + surplus', d.surplus, d.k);
} else if (!selOnlyCmp.equal) {
  console.log('\nSELECTOR/SPECIFICITY DIFFS (first 25 missing):');
  for (const d of detailLimit(selOnlyCmp.missing)) console.log(' - deficit', d.deficit, d.k);
  console.log('SELECTOR/SPECIFICITY DIFFS (first 25 added):');
  for (const d of detailLimit(selOnlyCmp.added)) console.log(' + surplus', d.surplus, d.k);
} else if (!ctxDeclCmp.equal) {
  console.log('\nCONTEXT/DECL DIFFS (first 25 missing):');
  for (const d of detailLimit(ctxDeclCmp.missing)) console.log(' - deficit', d.deficit, d.k);
  console.log('CONTEXT/DECL DIFFS (first 25 added):');
  for (const d of detailLimit(ctxDeclCmp.added)) console.log(' + surplus', d.surplus, d.k);
}
if (declsMissing.length || declsAdded.length) {
  console.log('\nUNIQUE DECL MISSING:', declsMissing);
  console.log('UNIQUE DECL ADDED:', declsAdded);
}
if (jsonOut) fs.writeFileSync(jsonOut, JSON.stringify(out, null, 2));

const ok = atomCmp.equal && selOnlyCmp.equal && ctxDeclCmp.equal && declsMissing.length === 0 && declsAdded.length === 0;
process.exitCode = ok ? 0 : 1;

if (orderReport) {
  // LCS of ordered atomic entries (key = context+selector+specificity+declarations, with multiplicity).
  const A = atomKeysBefore, B = atomKeysAfter;
  const n = A.length, m = B.length;
  const dp = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) dp[i][j] = A[i] === B[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const inLcsB = new Set();
  for (let i = 0, j = 0; i < n && j < m;) {
    if (A[i] === B[j]) { inLcsB.add(j); i++; j++; }
    else if (dp[i + 1][j] >= dp[i][j + 1]) i++;
    else j++;
  }
  const moved = [];
  for (let j = 0; j < m; j++) if (!inLcsB.has(j)) moved.push({ indexAfter: j, key: B[j] });
  console.log('\nORDER LCS: before=' + n + ' after=' + m + ' lcs=' + inLcsB.size + ' movedAfterEntries=' + moved.length);
  for (const mv of moved.slice(0, 40)) {
    let [ctx, atom, spec, decls] = JSON.parse(mv.key);
    console.log('  moved@' + mv.indexAfter, 'ctx=' + ctx, '| spec=' + spec, '| decls=' + decls.slice(0, 90), '| ' + atom.slice(0, 160));
  }
}

/* Cordys Lab – shared Showdown exporter, version 3. */
'use strict';
const path = require('node:path');
const fs = require('node:fs');
const {exportLearnsetSources} = require('./showdown_learnsets.cjs');
const {exportRegulationSources} = require('./showdown_regulations.cjs');
const {execFileSync} = require('node:child_process');
const toID = value => String(value ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');
const present = value => typeof value === 'string' && value.trim().length > 0;

// Match Showdown's text selection order, including mod-specific overrides.
// A missing localized mod text must not be replaced by a base-game translation.
function descriptionSource(effect, field, en, de, dex, baseGen) {
  if (effect.desc !== undefined || effect.shortDesc !== undefined) return 'custom_unverified';
  const keys = [dex.currentMod];
  for (let gen = dex.gen; gen < baseGen; gen++) keys.push(`gen${gen}`);
  for (const key of keys) {
    if (present(en?.[key]?.[field])) return present(de?.[key]?.[field]) ? 'showdown_de' : 'english_fallback';
  }
  if (present(de?.[field])) return 'showdown_de';
  if (present(en?.[field])) return 'english_fallback';
  return 'missing';
}
function texts(effect, table, dex, rawEN, rawDE, baseGen) {
  const en = dex.text.get(effect, 'en');
  const de = dex.text.get(effect, 'de');
  const rawEn = rawEN[table]?.[effect.id];
  const rawDe = rawDE[table]?.[effect.id];
  const status = {};
  for (const field of ['name', 'baseSpecies', 'forme']) {
    if (!present(de[field]) && !present(en[field])) continue;
    if (field === 'baseSpecies') {
      const base = rawDE[table]?.[toID(effect.baseSpecies)];
      status[field] = present(base?.baseSpecies ?? base?.name) ? 'showdown_de' : 'english_fallback';
    } else {
      status[field] = present(rawDe?.[field]) && rawDe[field] === de[field] ? 'showdown_de' : 'english_fallback';
    }
  }
  if (table !== 'Pokedex') {
    for (const field of ['desc', 'shortDesc']) {
      if (!present(de[field])) { status[field] = 'missing'; continue; }
      let source = descriptionSource(effect, field, rawEn, rawDe, dex, baseGen);
      if (source === 'missing') source = descriptionSource(effect, field === 'desc' ? 'shortDesc' : 'desc', rawEn, rawDe, dex, baseGen);
      status[field] = source;
    }
  }
  return {en, de, de_status: status};
}
// Preserve serializable data, not JS battle callbacks. Record omitted paths.
function serializable(value, omitted, key = '') {
  if (typeof value === 'function' || typeof value === 'undefined' || typeof value === 'symbol') {
    if (typeof value === 'function') omitted.push(key);
    return undefined;
  }
  if (value === null || typeof value !== 'object') return value;
  if (Array.isArray(value)) return value.map((v, i) => serializable(v, omitted, `${key}.${i}`) ?? null);
  return Object.fromEntries(Object.entries(value).flatMap(([k,v]) => {
    const result = serializable(v, omitted, key ? `${key}.${k}` : k);
    return result === undefined ? [] : [[k,result]];
  }));
}
function formatCandidates(Dex) {
  return Dex.formats.all().filter(f => /champions/i.test(`${f.mod} ${f.id} ${f.name}`) && /vgc|regulation|regm/i.test(`${f.id} ${f.name}`)).map(f => ({
    id: f.id, name: f.name, mod: f.mod, gameType: f.gameType,
    ruleset: f.ruleset || [], banlist: f.banlist || [], unbanlist: f.unbanlist || [],
    restricted: f.restricted || [], searchShow: f.searchShow, challengeShow: f.challengeShow,
  }));
}
function exportSnapshot(root) {
  const {Dex} = require(path.join(root, 'dist/sim/dex.js'));
  const {DexText} = require(path.join(root, 'dist/sim/dex-text.js'));
  const {TeamValidator} = require(path.join(root, 'dist/sim/team-validator.js'));
  const dex = Dex.mod('champions').includeData();
  if (dex.currentMod !== 'champions' || !dex.text?.get || !DexText?.loadRawTextData) throw new Error('Current Champions/text API unavailable');
  const rawEN = DexText.loadRawTextData('en');
  const rawDE = DexText.loadRawTextData('de');
  const tables = {};
  for (const [table, accessor] of Object.entries({Pokedex:'species', Moves:'moves', Abilities:'abilities', Items:'items'})) {
    if (!Object.keys(rawDE[table] || {}).length) throw new Error(`Missing German text table ${table}`);
    tables[table] = Object.fromEntries(Object.entries(dex.data[table]).map(([id, raw]) => {
      const effect = dex[accessor].get(id);
      const omitted = [];
      return [id, {data:serializable(raw, omitted), omitted_callbacks:omitted, text:texts(effect, table, dex, rawEN, rawDE, Dex.gen)}];
    }));
  }
  const omitted = [];
  const learnsets = serializable(dex.data.Learnsets, omitted);
  const typeChart = serializable(dex.data.TypeChart, omitted);
  const natures = serializable(dex.data.Natures, omitted);
  const names = {};
  for (const key of ['TypeNames','NatureNames','GenderNames','EggGroupNames','StatNames','StatShortNames','TargetNames','StatusNames']) {
    names[key] = {en:rawEN[key] || {}, de:rawDE[key] || {}};
  }
  const formats = formatCandidates(Dex);
  if (!formats.length) throw new Error('No Champions regulation candidates found');
  return {schema_version:1, mod:dex.currentMod, commit:execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim(), tables, learnsets, learnset_sources:exportLearnsetSources(Dex), regulation_sources:exportRegulationSources(Dex, TeamValidator), type_chart:typeChart, natures, names, format_candidates:formats};
}
if (require.main === module) {
  try {
    if (process.argv.length !== 4) throw new Error('Usage: node showdown_export.cjs SHOWDOWN_ROOT OUTPUT');
    const data = exportSnapshot(path.resolve(process.argv[2]));
    fs.writeFileSync(process.argv[3], JSON.stringify(data), {encoding:'utf8', flag:'wx'});
  } catch (error) { console.error(error.stack || error); process.exitCode = 1; }
}
module.exports = {descriptionSource, texts, serializable, formatCandidates, exportSnapshot};

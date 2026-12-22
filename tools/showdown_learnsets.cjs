/* Cordy's Lab — resolved learnset export, step 3e (version 1). */
'use strict';
const toID = value => String(value ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');

const sourceDefinitions = [
  {key: 'champions', mod: 'champions', generation: 9},
  {key: 'scarlet-violet', mod: 'gen9', generation: 9},
  {key: 'sword-shield', mod: 'gen8', generation: 8},
  {key: 'bdsp', mod: 'gen8bdsp', generation: 8},
];

function getFallbackLearnset(dex, species) {
  const candidateIds = [
    species.id,
    species.changesFrom ? toID(species.changesFrom) : null,
    species.baseSpecies ? toID(species.baseSpecies) : null,
  ].filter(Boolean);

  const mergedLearnset = {};
  let sourceSpecies = species;
  let foundDirectLearnset = false;

  for (const [position, candidateId] of [
    ...new Set(candidateIds)
  ].entries()) {
    const candidate = dex.species.get(candidateId);
    if (!candidate.exists) continue;

    const learnset = (
      dex.species.getLearnsetData(candidate.id).learnset || {}
    );
    if (!Object.keys(learnset).length) continue;

    if (position === 0) foundDirectLearnset = true;
    if (!foundDirectLearnset) sourceSpecies = candidate;

    for (const [moveId, methods] of Object.entries(learnset)) {
      mergedLearnset[moveId] = [
        ...new Set([...(mergedLearnset[moveId] || []), ...methods]),
      ];
    }
  }

  return {sourceSpecies, learnset: mergedLearnset};
}

function normalizeMoves(dex, moveIds) {
  const movesByNumber = new Map();

  for (const moveId of moveIds) {
    const move = dex.moves.get(moveId);
    if (
      !move.exists ||
      move.isNonstandard ||
      move.num <= 0 ||
      move.num === 1000
    ) continue;

    const existing = movesByNumber.get(move.num);
    if (existing && existing.api_name !== move.id) {
      throw new Error(
        `Move ID ${move.num} is both ${existing.api_name} and ${move.id}`
      );
    }

    movesByNumber.set(move.num, {
      move_id: move.num,
      api_name: move.id,
    });
  }

  return [...movesByNumber.values()].sort(
    (left, right) => left.move_id - right.move_id
  );
}

function getChampionsMoves(dex, species) {
  // Pokémon Showdown resolves the complete valid movepool for the current
  // generation/mod, including inherited/pre-evolution learnsets.
  if (typeof dex.species.getMovePool !== 'function') throw new Error('Showdown getMovePool unavailable');
  const movePool = dex.species.getMovePool(species.id);
  return {
    sourceSpecies: species,
    moves: normalizeMoves(dex, movePool),
  };
}

function getFallbackMoves(dex, species, generation) {
  const {sourceSpecies, learnset} = getFallbackLearnset(dex, species);
  const generationPrefix = String(generation);
  const moveIds = [];

  for (const [moveId, learningMethods] of Object.entries(learnset)) {
    if (
      !Array.isArray(learningMethods) ||
      !learningMethods.some(
        method => String(method).startsWith(generationPrefix)
      )
    ) continue;

    moveIds.push(moveId);
  }

  return {
    sourceSpecies,
    moves: normalizeMoves(dex, moveIds),
  };
}

function buildEntry(dex, species, source) {
  const {sourceSpecies, moves} = source.key === 'champions'
    ? getChampionsMoves(dex, species)
    : getFallbackMoves(dex, species, source.generation);

  if (!moves.length) return null;

  const abilities = Object.values(species.abilities || {})
    .map(ability => toID(ability))
    .filter(Boolean)
    .sort();

  return {
    showdown_id: species.id,
    name_en: species.name,
    national_dex: species.num,
    base_species_id: toID(species.baseSpecies),
    form: species.forme || null,
    learnset_source_id: sourceSpecies.id,
    types: (species.types || []).map(type => type.toLowerCase()),
    base_stats: {
      hp: species.baseStats.hp,
      atk: species.baseStats.atk,
      def: species.baseStats.def,
      spa: species.baseStats.spa,
      spd: species.baseStats.spd,
      spe: species.baseStats.spe,
    },
    abilities,
    moves,
  };
}

function exportSource(Dex, source) {
  const dex = Dex.mod(source.mod).includeData();

  // Export all real forms for Champions: even an older regulation may list
  // a form not currently legal. Regulation legality is handled by the importer.
  const speciesList = dex.species.all().filter(species => (
    species.exists &&
    species.num > 0 &&
    (
      source.key === 'champions' ||
      !species.isNonstandard
    )
  ));

  const entries = [];
  const seenIds = new Set();

  for (const species of speciesList) {
    if (!species.exists || species.num <= 0) continue;
    if (seenIds.has(species.id)) continue;

    const entry = buildEntry(dex, species, source);
    if (!entry) continue;

    entries.push(entry);
    seenIds.add(species.id);
  }

  entries.sort((left, right) => (
    left.national_dex - right.national_dex ||
    left.showdown_id.localeCompare(right.showdown_id)
  ));

  if (!entries.length) throw new Error(`Empty learnset source: ${source.key}`);
  return {key: source.key, mod: source.mod, generation: source.generation, entries};
}


function exportLearnsetSources(Dex) {
  return Object.fromEntries(sourceDefinitions.map(source => {
    const exported = exportSource(Dex, source);
    return [exported.key, exported];
  }));
}

module.exports = {exportLearnsetSources, getChampionsMoves, getFallbackMoves, normalizeMoves};

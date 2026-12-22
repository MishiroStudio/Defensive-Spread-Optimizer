/* Cordy's Lab — regulation legality export, step 4 (version 1). */
'use strict';
const toID = value => String(value ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');
const FORMAT = /^\[Gen \d+ Champions\] VGC (\d{4}) Reg(?:ulation)? ([A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)(?: \((Bo3)\))?$/i;

function regulationFormat(format) {
  const match = FORMAT.exec(format.name || '');
  if (!match || !String(format.mod || '').startsWith('champions') || format.gameType !== 'doubles') return null;
  return {id: format.id, name: format.name, mod: format.mod,
    year: Number(match[1]), code: match[2].toUpperCase(), is_bo3: Boolean(match[3])};
}

function exportFormatLegality(validator, format) {
  const dex = validator.dex;
  if (dex.currentMod !== format.mod || typeof validator.checkSpecies !== 'function' ||
      typeof validator.checkItem !== 'function') {
    throw new Error(`Wrong or unsupported validator for ${format.id}`);
  }
  const items = [];
  for (const item of dex.items.all()) {
    // Match the existing held-item catalog scope (no Poké Balls or
    // simulator-only numeric IDs). The rule table includes direct bans.
    if (!item.exists || item.num <= 0 || item.isPokeball) continue;
    const problem = validator.checkItem({name:'Holder'}, item, {});
    items.push({id:item.id, num:item.num, legal:!problem});
  }
  const legalItems = new Set(items.filter(item => item.legal).map(item => item.id));
  const pokemon = [];
  for (const species of dex.species.all()) {
    if (!species.exists || species.num <= 0 || species.placeholderFor) continue;
    let base = species;
    if (species.isMega || species.isPrimal) {
      // Check the selectable base + tier forme together so a Mega tag ban
      // or a ban on the base Pokémon is not accidentally bypassed.
      const baseName = typeof species.battleOnly === 'string' ? species.battleOnly : species.baseSpecies;
      base = dex.species.get(baseName);
      if (!base.exists || base.num !== species.num) throw new Error(`Missing base for ${species.id}`);
    }
    const set = {name:base.name, species:base.name, ability:base.abilities?.['0'] || '', gigantamax:false};
    const setHas = {};
    let reason = validator.checkSpecies(set, base, species, setHas);
    // Flat Rules can mark battle-only/unselectable forms 'Illegal' without
    // checkSpecies flagging them. Cordy's roster does not offer such forms.
    if (!reason && species.tier === 'Illegal') reason = 'Illegal tier / unselectable form';
    if (!reason && typeof validator.checkType === 'function') {
      for (const type of base.types || []) {
        reason = validator.checkType(set, dex.types.get(type), setHas);
        if (reason) break;
      }
    }
    if (!reason && species.requiredItems?.length &&
        !species.requiredItems.some(name => legalItems.has(dex.items.get(name).id))) {
      reason = 'No required item available in this format';
    }
    pokemon.push({id:species.id, num:species.num, base_species_id:toID(species.baseSpecies),
      legal:!reason, ...(reason ? {reason:String(reason)} : {})});
  }
  const byID = (a,b) => a.id.localeCompare(b.id);
  if (!pokemon.some(p => p.legal) || !items.some(i => i.legal)) throw new Error(`Empty legal pool for ${format.id}`);
  return {...format, pokemon:pokemon.sort(byID), items:items.sort(byID)};
}

function exportRegulationSources(Dex, TeamValidator) {
  const candidates = Dex.formats.all().map(regulationFormat).filter(Boolean);
  if (!candidates.length) throw new Error('No Champions VGC regulations found');
  const currentID = Dex.formats.get('vgc').id;
  // Do not guess from alphabetical code or mutable mod names; VGC may
  // intentionally return to an earlier format.
  if (!candidates.some(format => format.id === currentID)) {
    throw new Error(`Showdown vgc alias is not a recognized Champions format: ${currentID}`);
  }
  return {current_format_id:currentID,
    formats:candidates.map(format => exportFormatLegality(new TeamValidator(format.id, Dex), format))};
}
module.exports = {regulationFormat, exportFormatLegality, exportRegulationSources};

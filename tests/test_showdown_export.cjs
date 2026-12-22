/* Cordys Lab – snapshot exporter tests, version 1. */
const assert = require('node:assert/strict');
const {descriptionSource, texts, serializable, formatCandidates} = require('../tools/showdown_export.cjs');
const dex = {currentMod:'champions',gen:9};
const en = {name:'Fake Out',desc:'base',champions:{desc:'changed'}};
const de = {name:'Mogelhieb',desc:'Basis'};
assert.equal(descriptionSource({},'desc',en,de,dex,9),'english_fallback');
assert.equal(descriptionSource({},'desc',en,{...de,champions:{desc:'geändert'}},dex,9),'showdown_de');
assert.equal(descriptionSource({},'desc',{desc:'base'},de,dex,9),'showdown_de');
assert.equal(descriptionSource({desc:'custom'},'desc',en,de,dex,9),'custom_unverified');
assert.equal(descriptionSource({},'shortDesc',en,de,dex,9),'missing');
const result = texts({id:'fakeout'},'Moves',{...dex,text:{get:(_,lang)=>lang==='en'?{name:'Fake Out',desc:'changed',shortDesc:'changed'}:{name:'Mogelhieb',desc:'changed',shortDesc:'changed'}}},{Moves:{fakeout:en}},{Moves:{fakeout:de}},9);
assert.equal(result.de_status.name,'showdown_de');
assert.equal(result.de_status.shortDesc,'english_fallback');
const omitted=[];
assert.deepEqual(serializable({power:40,onHit(){},nested:{onTry(){},flag:true}},omitted),{power:40,nested:{flag:true}});
assert.deepEqual(omitted,['onHit','nested.onTry']);
assert.equal(formatCandidates({formats:{all:()=>[{id:'gen9championsvgc2026regmd',name:'Champions VGC Regulation M-D',mod:'champions'},{id:'gen9vgc',name:'VGC',mod:'gen9'}]}}).length,1);
console.log('Exporter unit tests passed');

// Learnset resolver: current Champions uses Showdown's resolved pool, not
// raw base-game learnsets or an independently merged pre-evolution pool.
const {getChampionsMoves, getFallbackMoves} = require('../tools/showdown_learnsets.cjs');
const species = {id:'sample', name:'Sample', baseSpecies:'Sample', exists:true};
const moves = {
  legal:{id:'legal', num:1, exists:true},
  removed:{id:'removed', num:2, exists:true, isNonstandard:'Past'},
  old:{id:'old', num:3, exists:true},
  fictional:{id:'fictional', num:1000, exists:true},
};
let called = false;
const fixtureDex = {
  species:{
    getMovePool(id){assert.equal(id, 'sample'); called = true; return new Set(['legal','removed','fictional']);},
    get:id=>({...species,id}),
    getLearnsetData:()=>({learnset:{legal:['9M'],old:['8L1'],removed:['9M']}}),
  },
  moves:{get:id=>moves[id] || {exists:false}},
};
assert.deepEqual(getChampionsMoves(fixtureDex,species).moves,[{move_id:1,api_name:'legal'}]);
assert.equal(called,true);
assert.deepEqual(getFallbackMoves(fixtureDex,species,8).moves,[{move_id:3,api_name:'old'}]);
console.log('Resolved learnset exporter tests passed');

// Format discovery: distinguish VGC doubles from BSS, dedupe in Python.
const {regulationFormat, exportFormatLegality} = require('../tools/showdown_regulations.cjs');
const vgc = {id:'gen9championsvgc2027regmebo3', name:'[Gen 9 Champions] VGC 2027 Reg M-E (Bo3)', mod:'champions', gameType:'doubles'};
assert.equal(regulationFormat(vgc).code,'M-E');
assert.equal(regulationFormat(vgc).is_bo3,true);
assert.equal(regulationFormat({...vgc,name:'[Gen 9 Champions] BSS Reg M-E'}),null);
const samplePokemon = {id:'sample', name:'Sample', num:1, exists:true, baseSpecies:'Sample', tier:'OU', abilities:{'0':'Sample'}};
const sampleItem = {id:'sampleitem', name:'Sample Item', num:1, exists:true};
const legalFixture = {
  dex:{currentMod:'champions',species:{all:()=>[samplePokemon,{...samplePokemon,id:'illegal',tier:'Illegal'}]},
       items:{all:()=>[sampleItem,{...sampleItem,id:'banned',num:2}] }},
  checkSpecies:()=>null,
  checkItem:(_, item)=>item.id==='banned'?'banned':null,
};
const validated = exportFormatLegality(legalFixture,regulationFormat(vgc));
assert.equal(validated.pokemon.find(p=>p.id==='illegal').legal,false);
assert.equal(validated.pokemon.find(p=>p.id==='sample').legal,true);
assert.equal(validated.items.find(i=>i.id==='banned').legal,false);
assert.equal(validated.items.find(i=>i.id==='sampleitem').legal,true);
console.log('Regulation exporter unit tests passed');

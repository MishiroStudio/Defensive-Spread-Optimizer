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

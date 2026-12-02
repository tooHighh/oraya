'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const window={};
vm.runInNewContext(fs.readFileSync('intents.js','utf8'),{window});
const intents=window.OrayaIntents;

test('historical visual questions route to bounded semantic recall in English and French',()=>{
  for(const [language,queries] of Object.entries({en:['Where did I last see my keys?','What did I see on the table?','What objects did I see?','What was written on the document yesterday?','What was the last sign I captured?'],fr:['Où ai-je vu mes clés pour la dernière fois ?','Qu’est-ce que j’ai vu sur la table ?','Quels objets ai-je vus ?','Qu’est-ce qui était écrit sur le document hier ?','Quel est le dernier panneau capturé ?']})){
    for(const query of queries){const result=intents.history(query,language);assert.equal(result.mode,'semantic',query);assert.equal(result.query,query);assert.equal(intents.visual(query,language),false);}
  }
});

test('current image text questions stay current and do not become history retrieval',()=>{
  for(const [language,query] of [['en','What is written on this sign?'],['en','Explain this text.'],['fr','Explique ce texte.'],['fr','Qu’est-ce qui est écrit sur ce document ?']]){
    assert.equal(intents.history(query,language),null);assert.equal(intents.visual(query,language),true);
  }
});

test('legacy exact OCR-history commands and literal keyword routing remain intact',()=>{
  assert.deepEqual(JSON.parse(JSON.stringify(intents.history('What was the last text you read','en'))),{mode:'last'});
  assert.deepEqual(JSON.parse(JSON.stringify(intents.history('Find earlier text containing ROOM','en'))),{mode:'search',keyword:'ROOM'});
  assert.equal(intents.visual('Describe this image yesterday.','en'),false);
});

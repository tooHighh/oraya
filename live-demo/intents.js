/* Conservative predefined intents. Keyword suffixes are never normalized or translated. */
'use strict';
window.OrayaIntents={
 normalize(value){return value.normalize('NFC').trim().toLowerCase().replace(/[’‘]/gu,"'").replace(/\s+/gu,' ').replace(/\s*[?.!]$/u,'');},
 ocr(question,lang=L.lang){const value=this.normalize(question);return (lang==='fr'?[
 'que dit ceci',"qu'est-ce qui est écrit ici","qu'est-ce que ça dit",'lis le texte devant moi','lis ce texte','lis le texte visible','que dit le texte','lis le texte','peux-tu lire ce texte'
 ]:['what does this say','read the text in front of me','what is written here','read this text','read the visible text','what does the text say','read the text','can you read this text']).includes(value);},
 history(question,lang=L.lang){
  const value=this.normalize(question),phrases=lang==='fr'?{
   'quel est le dernier texte que tu as lu':'last','lis la capture précédente':'previous','lis la capture precedente':'previous','quel texte as-tu lu au cours des cinq dernières minutes':'window','quel texte as-tu lu dans les cinq dernières minutes':'window'
  }:{'what was the last text you read':'last','read the previous capture':'previous','what text did you read in the last five minutes':'window'};
  if(phrases[value])return {mode:phrases[value]};
  // Prefix matching uses a separate view; the keyword is sliced from the original question.
  const prefixes=lang==='fr'?['trouve du texte contenant','cherche du texte contenant','retrouve le texte contenant','trouve un texte antérieur contenant']:['find earlier text containing'];
  const original=question.trim();let offset=null;
  for(const space of original.matchAll(/\s+/gu)){
    const phrase=original.slice(0,space.index).normalize('NFC').toLowerCase().replace(/\s+/gu,' ');
    if(prefixes.includes(phrase)){offset=space.index+space[0].length;break;}
  }
  if(offset===null){
   const historical=lang==='fr'
    ? /^(?:où ai-je vu|qu'est-ce que j'ai vu|quels? objets ai-je vus?|qu'est-ce qui était écrit|quel est le dernier (?:panneau|texte|signe)|qu'est-ce que j'ai capturé)\b/u.test(value)
    : /^(?:where did i last see|what did i see|what objects did i see|what was written|what was the last (?:sign|document)|what did i capture)\b/u.test(value);
   return historical?{mode:'semantic',query:question.trim()}:null;
  }
  let keyword=original.slice(offset).replace(/\s*[?.!]$/u,'');
  if((keyword.startsWith('"')&&keyword.endsWith('"'))||(keyword.startsWith('«')&&keyword.endsWith('»')))keyword=keyword.slice(1,-1);
  else if(!/^[\p{L}\p{M}\p{N}]+(?:['’\-][\p{L}\p{M}\p{N}]+)*$/u.test(keyword))return null;
  return keyword.length>0&&keyword.length<=200&&!/[\u0000-\u001f\u007f]/u.test(keyword)?{mode:'search',keyword}:null;
 },
 visual(question,lang=L.lang){
  const value=this.normalize(question);
  // Visual capture supports one short request at a time. Do not let a valid
  // prefix turn a compound or adversarial question into an implicit capture.
  if(/[;]|\b(?:and|also|then|but|plus|et|aussi|puis|mais)\b|\?/u.test(value))return false;
  // A historical or safety/identity/text request must never become a fresh visual capture.
  if(/\b(was|were|did|earlier|before|previous|last|yesterday|monday|tuesday|wednesday|thursday|friday|saturday|sunday|remember|ago|safe|safety|cross|crossing|route|medicine|medical|identify|who|name|age|gender|ethnicity|race|religion|disability|translate)\b/u.test(value))return false;
  if(lang==='fr'){
    if(/(?:^|[^\p{L}])(hier|veille|avant|auparavant|autrefois|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|ancien|ancienne|mémoire|enregistré|enregistrée|lu|vu|avais|aviez|tôt|dernier|dernière|derniers|dernières|précédent|précédente|était|étaient|passé|passée|sécurité|sûr|sûre|traverser|traversée|route|médicament|médical|identifie|nom|âge|genre|origine|religion|handicap|souviens|minutes)(?:$|[^\p{L}])/u.test(value))return false;
    return /^(?:qu'y a-t-il devant moi|décris (?:cette image|cette photo|ceci|la vue actuelle)(?:[, ].*)?|que vois-tu (?:ici|devant moi|dans cette image|sur cette photo)|(?:que dit|qu'est-ce qui est écrit sur) (?:ce|cette) [\p{L}\p{M}-]+|(?:lis|explique) (?:ce|cette) (?:texte|document|panneau|étiquette)(?:[, ].*)?|de quelle couleur est (?:cette|cet|ce) [\p{L}\p{M}-]+|combien de [\p{L}\p{M}-]+ (?:dans|sur) cette (?:image|photo)|y a-t-il (?:un|une|des) [\p{L}\p{M}-]+ (?:ici|dans cette image|devant moi))$/u.test(value);
  }
  if(/^(?:read|explain) (?:this|that) (?:text|document|sign|label)(?:[, ].*)?$/u.test(value))return true;
  return /^(what|which|how many|describe|is there|are there)\b/u.test(value)&&/\b(this|these|that|those|here|image|photo|camera|current view|in front of me)\b/u.test(value);
 }
};

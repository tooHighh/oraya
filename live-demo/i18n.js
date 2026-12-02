/* Only the language preference persists. Evidence, questions and consent do not. */
'use strict';
window.L = (() => {
  const dictionaries=window.ORAYA_TRANSLATIONS, reverse=new Map(Object.entries(dictionaries.en).map(([k,v])=>[v,k]));
  for(const [key,value] of Object.entries(dictionaries.fr))reverse.set(value,key);
  const phone=document.body.dataset.role==='phone';let lang='en';
  if(phone||document.body.dataset.role==='viewer'){try{const saved=localStorage.getItem('oraya.language');if(saved==='en'||saved==='fr')lang=saved;}catch{}}
  function t(key,args=[]){const value=dictionaries[lang]?.[key]??dictionaries.en[key]??key;return value.replace(/\{(\d+)\}/gu,(whole,i)=>i<args.length?String(args[i]):whole);}
  function message(value){return reverse.has(value)?t(reverse.get(value)):value;}
  function time(value){const date=new Date(value);return Number.isFinite(date.getTime())?new Intl.DateTimeFormat(lang==='fr'?'fr-FR':'en-US',{dateStyle:'medium',timeStyle:'long',timeZone:'UTC'}).format(date):value;}
  for(const node of document.querySelectorAll('[aria-label], [alt]'))for(const attr of ['aria-label','alt']){
    const key=reverse.get(node.getAttribute(attr));if(key)node.setAttribute('data-i18n-'+attr,key);
  }
  function apply(){
    document.documentElement.lang=lang;
    for(const node of document.querySelectorAll('[data-i18n]'))node.textContent=t(node.dataset.i18n);
    for(const attr of ['aria-label','alt'])for(const node of document.querySelectorAll('[data-i18n-'+attr+']'))node.setAttribute(attr,t(node.getAttribute('data-i18n-'+attr)));
    const select=document.querySelector('#language');if(select)select.value=lang;
  }
  apply();
  document.querySelector('#language')?.addEventListener('change',event=>{
    const next=event.target.value;if(!['en','fr'].includes(next)||next===lang)return;
    const previous=lang;lang=next;let saved=true;
    try{localStorage.setItem('oraya.language',lang);}catch{saved=false;}
    apply();window.dispatchEvent(new CustomEvent('oraya-language',{detail:{previous,language:lang}}));
    document.querySelector('#language-status').textContent=t(saved?(phone?'language_changed':'dash_language_changed'):'preference_temporary');
  });
  return {t,message,time,apply,get lang(){return lang;},get locale(){return lang==='fr'?'fr-FR':'en-US';}};
})();

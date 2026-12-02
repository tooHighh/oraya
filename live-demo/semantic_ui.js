/* Optional local semantic controls. Never substitutes literal search. No storage/speech. */
(function(root){'use strict';
function coverage(value,model){
 if(!value)return L.t('sem_coverage_unknown');
 return (model?.test_double?L.t('sem_test_double')+' ':'')+L.t('sem_coverage',[value.indexed,value.eligible,value.pending,value.empty_skipped,value.failed||0])+ ' '+L.t(value.complete?'sem_complete':'sem_incomplete');
}
class SemanticUI{
 constructor({request,search,busy,version}){
  Object.assign(this,{request,search,busy,version});this.info=null;this.epoch=0;this.controller=null;this.key='sem_unavailable';
  document.getElementById('semantic-refresh').addEventListener('click',()=>this.refresh());document.getElementById('semantic-index').addEventListener('click',()=>this.index());
  document.getElementById('semantic-search').addEventListener('click',()=>{
   if(!this.info?.backend.available){this.say('sem_unavailable');return;}
   if(this.busy()){this.say('sem_busy');return;}const query=document.getElementById('semantic-query').value;
   if(!query.trim()||Array.from(query).length>500){this.say('sem_query_error');return;}
   this.search(query);
  });
  window.addEventListener('oraya-language',()=>this.render());this.render();
 }
 say(key){this.key=key;const n=document.getElementById('semantic-status'),text=L.t(key);if(n.textContent!==text)n.textContent=text;}
 render(){
  const ready=!!this.info?.backend.available;document.getElementById('semantic-search').setAttribute('aria-disabled',String(!ready));document.getElementById('semantic-index').setAttribute('aria-disabled',String(!ready||!!this.controller));
  document.getElementById('semantic-index-coverage').textContent=coverage(this.info?.coverage,this.info?.backend.identity);
  const m=this.info?.backend.identity;document.getElementById('semantic-model').textContent=m?L.t('sem_model',[m.identifier,m.revision,m.dimension,m.normalization])+(m.test_double?' '+L.t('sem_test_double'):''):L.t('sem_no_model');this.say(this.key);
 }
 joined(ready=Promise.resolve()){this.dispose();this.info=null;this.key='sem_checking';const epoch=this.epoch;ready.catch(()=>{}).then(()=>{if(epoch===this.epoch)this.refresh();});}
 async refresh(){
  if(this.controller)return;const epoch=++this.epoch;this.controller=new AbortController();this.say('sem_checking');
  try{const result=await this.request('status',{},this.controller.signal);if(epoch!==this.epoch)return;this.info=result;this.key=result.backend.available?'sem_ready':'sem_unavailable';}
  catch{if(epoch===this.epoch)this.key='sem_status_failed';}
  finally{if(epoch===this.epoch){this.controller=null;this.render();}}
 }
 async index(){
  if(!this.info?.backend.available){this.say('sem_unavailable');return;}if(this.controller||this.busy()){this.say('sem_busy');return;}
  const epoch=++this.epoch,version=this.version();this.controller=new AbortController();this.say('sem_indexing');this.render();
  try{const result=await this.request('index',{retry:true},this.controller.signal);if(epoch!==this.epoch)return;if(version!==this.version()){this.key='sem_changed';return;}
   this.info={backend:{available:true,identity:result.model,test_double:result.model.test_double},coverage:result.coverage};this.key=result.coverage.complete?'sem_indexed':'sem_partial';
  }catch(error){if(epoch===this.epoch)this.key=errorKey(error.code);}
  finally{if(epoch===this.epoch){this.controller=null;this.render();}}
 }
 dispose(){++this.epoch;this.controller?.abort();this.controller=null;}
}
function errorKey(code){return ({semantic_unavailable:'sem_unavailable',semantic_busy:'sem_busy',semantic_changed:'sem_changed',semantic_storage:'sem_storage',semantic_filter:'sem_query_error',semantic_query:'sem_query_error',semantic_model:'sem_invalid_index',semantic_vector:'sem_invalid_index',semantic_timeout:'sem_backend_error',semantic_backend_failed:'sem_backend_error'})[code]||'sem_index_error';}
root.OrayaSemantic={SemanticUI,coverage,errorKey};
})(globalThis);

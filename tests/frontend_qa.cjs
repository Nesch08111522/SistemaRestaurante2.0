const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('app/static/js/' + name, 'utf8');

test('database rows become valid escaped cards with working business links', () => {
  const context = vm.createContext({window: {}});
  for (const file of ['forest/processor.js', 'forest/logic-rules.js', 'forest/ui.js']) vm.runInContext(read(file), context);
  const r = context.window.ForestProcessor.restaurant({id_restaurante:7,nombre:'<script>bad</script>',distrito:'Trujillo',precio_promedio:25});
  const html = context.window.ForestUI.renderRestaurantCard(r);
  assert.ok(html.includes('/negocio/7'));
  assert.ok(html.includes('&lt;script&gt;'));
  assert.ok(!html.includes('<script>'));
  assert.equal(r.avg_price, 25);
});

test('home controller tolerates absent optional map, filters and modal', () => {
  const listeners = [];
  const element = {addEventListener(){}};
  const context = vm.createContext({window: {}, document: {
    addEventListener(event, fn) {listeners.push(fn)},
    body: {classList: {contains: () => true}},
    getElementById: id => id === 'search-form' ? element : null,
    querySelector: () => null,
  }, matchMedia: () => ({addEventListener(){}})});
  vm.runInContext(read('forest/controller.js'), context);
  assert.doesNotThrow(() => listeners[0]());
});

test('search uses GET and renders Spanish API response', async () => {
  let requested;
  const context = vm.createContext({window: {}, document: {
    addEventListener(){}, getElementById: () => null, querySelector: () => null
  }, URLSearchParams, AbortController, FormData: class {get(){return 'ceviche'}},
  fetch: async (url, options) => {requested={url,options}; return {ok:true,json:async()=>({restaurantes:[{id_restaurante:1}]})}}, console});
  vm.runInContext(read('search.js') + ';globalThis.Search = RealTimeSearch;', context);
  const search = new context.Search();
  let results;
  search.updateResults = value => {results=value};
  search.updateMapMarkers = () => {};
  await search.performSearch();
  assert.ok(requested.url.includes('/descubrir/api/restaurants?q=ceviche'));
  assert.equal(requested.options.method, undefined);
  assert.equal(results[0].id_restaurante, 1);
});

test('recommendation sends CSRF and renders real dishes in its own section', async () => {
  const calls = [], target = {textContent:'', innerHTML:''};
  const json = body => ({ok:true, headers:{get:()=>'application/json'}, json:async()=>body});
  const context = vm.createContext({window:{}, document:{addEventListener(){}, querySelector:()=>({content:'csrf-test'})}, console,
    fetch:async (url, options) => { calls.push({url,options}); return url.endsWith('/interpret')
      ? json({success:true, interpretacion:{preferencias:['criollo'], restricciones:[]}})
      : json({success:true,recomendacion:{items:[{id:8,nombre:'Papa a la huancaína',restaurante:'La Huaca'}],candidatos:[{id:8,id_restaurante:4,precio:18}]}}); }});
  vm.runInContext(read('app.js') + ';globalThis.Controller = AppController;', context);
  const controller = Object.create(context.Controller.prototype);
  controller.elements = {resultsGrid:{}}; controller.state = {};
  await controller.getRecommendations('comida criolla', target);
  assert.equal(calls.length, 2);
  assert.equal(calls[0].options.headers['X-CSRFToken'], 'csrf-test');
  assert.equal(calls[1].options.headers['X-CSRFToken'], 'csrf-test');
  assert.match(target.innerHTML, /Papa a la huancaína/);
  assert.match(target.innerHTML, /restaurante_id=4/);
});

test('market text search understands restaurant cuisine and dish terms', () => {
  const handlers = {};
  const input = {value:'', addEventListener:(event, fn)=>{handlers['input:'+event]=fn}};
  const form = {addEventListener(){}, elements:{}};
  const cards = [
    {dataset:{id:'1',search:'Arroz chaufa pollo',cuisine:'Cocina chifa peruano-china'}, hidden:false},
    {dataset:{id:'2',search:'Ceviche pescado',cuisine:'Marina'}, hidden:false},
  ];
  const count = {}, empty = {}, button = {addEventListener(){}};
  const nodes = {'catalog-search':input,'results-count':count,'market-empty':empty,'market-filters':form,'market-filter-status':{},'market-recommend':button};
  const context = vm.createContext({document:{getElementById:id=>nodes[id],querySelectorAll:selector=>selector.includes('[data-card]')?cards:[]}, URLSearchParams, AbortController, console});
  const template = fs.readFileSync('app/templates/market/index.html','utf8');
  const script = template.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
  vm.runInContext(script, context);
  input.value='comida china'; handlers['input:input']();
  assert.equal(cards[0].hidden, false); assert.equal(cards[1].hidden, true);
  input.value='comida marina'; handlers['input:input']();
  assert.equal(cards[0].hidden, true); assert.equal(cards[1].hidden, false);
});

test('market recommendation refreshes filters before rendering results', async () => {
  const handlers = {}, calls = [];
  const input = {value:'comida china', addEventListener(){}};
  const form = {addEventListener(){}, elements:{max_price:{value:'30'}, dieta:{value:''}, alergeno_modo:{value:''}}};
  const card = {dataset:{id:'12',search:'Arroz chaufa',cuisine:'Chifa'},hidden:false};
  const status = {}, count = {}, empty = {}, filterStatus = {};
  const nodes = {'catalog-search':input,'results-count':count,'market-empty':empty,'market-filters':form,'market-filter-status':filterStatus,'market-status':status,'market-recommend':{addEventListener:(event,fn)=>{handlers[event]=fn}}};
  const context = vm.createContext({document:{getElementById:id=>nodes[id],querySelectorAll:selector=>selector.includes('[data-card]')?[card]:[],querySelector:()=>({content:'csrf'})}, URLSearchParams, AbortController, console, clearTimeout,
    FormData:class { *[Symbol.iterator](){yield ['max_price','30']} },
    fetch:async url=>{calls.push(String(url));return {ok:true,json:async()=>String(url).includes('/api/dishes?')?{success:true,platos:[{id_plato:12}]}:String(url).endsWith('/interpret')?{success:true,interpretacion:{preferencias:['chifa']}}:{success:true,recomendacion:{items:[{id:12}]}}};}});
  const template=fs.readFileSync('app/templates/market/index.html','utf8');
  vm.runInContext(template.match(/<script>\s*([\s\S]*?)<\/script>/)[1],context);
  await handlers.click();
  assert.match(calls[0], /\/api\/dishes\?/);
  assert.equal(card.hidden,false);
  assert.match(status.textContent,/coinciden/);
});

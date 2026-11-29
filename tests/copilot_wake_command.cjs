const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require.resolve('../app/static/js/copilot-wake.js'), 'utf8');
function fixture(inCopilot) {
  const nodes = {};
  for (const id of ['sr-wake', 'sr-wake-toggle', 'sr-wake-enable', 'sr-wake-disable', 'sr-wake-status']) {
    nodes[id] = {dataset: {copilotUrl: '/copilot'}, handlers: {}, addEventListener(k, f) { this.handlers[k] = f; }};
  }
  if (inCopilot) nodes['copilot-question'] = {};
  const result = {events: [], starts: 0, aborts: 0};
  class Speech {
    constructor() { this.handlers = {}; result.recognition = this; }
    addEventListener(k, f) { this.handlers[k] = f; }
    start() { result.starts++; }
    abort() { result.aborts++; }
  }
  const document = {hidden: false, getElementById: id => nodes[id], addEventListener() {}, dispatchEvent: event => result.events.push(event)};
  const window = {SpeechRecognition: Speech, addEventListener() {}, location: {origin: 'https://restaurant.test', assign(url) {result.url = url;}}};
  vm.runInNewContext(source, {window, document, URL, Map, Set, setTimeout: () => 1, clearTimeout() {},
    localStorage: {getItem() {return null;}, setItem() {}}, CustomEvent: class {constructor(name, options) {this.type = name; this.detail = options.detail;}}});
  result.nodes = nodes;
  result.say = text => {const item = [{transcript: text}]; item.isFinal = true; result.recognition.handlers.result({resultIndex: 0, results: [item]});};
  return result;
}
for (const local of [false, true]) {
  const state = fixture(local);
  assert.equal(state.starts, 0, 'No microphone on page load');
  state.nodes['sr-wake-enable'].handlers.click();
  assert.equal(state.starts, 1);
  state.say('consulta sin palabra de activación');
  assert.equal(state.aborts, 0);
  state.say('hola smart copilot quiero ver mi carta');
  assert.equal(state.aborts, 1);
  assert.equal(state.events.length, 0, 'Wait for microphone release before handoff');
  state.recognition.handlers.end();
  if (local) {
    assert.equal(state.events[0].type, 'smartresto:copilot-wake');
    assert.equal(state.events[0].detail.transcript, 'quiero ver mi carta');
  } else {
    const target = new URL(state.url);
    assert.equal(target.pathname, '/copilot');
    assert.equal(target.searchParams.get('voice'), '1');
    assert.equal(target.searchParams.get('voice_intent'), 'quiero ver mi carta');
  }
}
const stopped = fixture(true);
stopped.nodes['sr-wake-enable'].handlers.click();
stopped.nodes['sr-wake-disable'].handlers.click();
stopped.say('hola smart copilot');
stopped.recognition.handlers.end();
assert.equal(stopped.events.length, 0);
assert.equal(stopped.starts, 1);
console.log('PASS: explicit microphone activation, wake phrase, ignored speech, same-page event, navigation handoff and stop');

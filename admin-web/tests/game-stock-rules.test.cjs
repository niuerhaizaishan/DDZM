const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

function load(relativePath) {
  const file = path.resolve(__dirname, '..', relativePath);
  const module = { exports: {} };
  const code = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 }
  }).outputText;
  vm.runInNewContext(code, {
    module, exports: module.exports,
    require: specifier => load(path.relative(path.resolve(__dirname, '..'), path.resolve(path.dirname(file), specifier + '.ts')))
  }, { filename: file });
  return module.exports;
}

const { ruleSchema, validateRules } = load('src/components/games/ruleSchema.ts');
const { stockPushTimesError, normalizeStockPushTimes, defaultStockPushTimes, stockReportTimeError } = load('src/components/business/phase4Schema.ts');
const texas = () => ({ ...Object.fromEntries(ruleSchema['texas-holdem'].map(field => [field.key, field.type === 'boolean' ? true : field.min ?? 1])), big_blind_percent: 2 });

test('new tournament controls accept disabled limits and strict boundaries', () => {
  const draft = texas();
  assert.equal(validateRules('texas-holdem', draft), '');
  for (const [key, value] of [['brawl_daily_start_limit', 100], ['deathmatch_daily_start_limit', 100], ['brawl_max_hands', 100], ['brawl_action_timeout_seconds', 3600], ['brawl_timeout_kick_threshold', 10], ['brawl_exit_penalty_percent', 100]]) {
    assert.equal(validateRules('texas-holdem', { ...draft, [key]: value }), '', key);
  }
  for (const [key, value] of [['brawl_daily_start_limit', 0], ['brawl_max_hands', 101], ['brawl_action_timeout_seconds', 9], ['brawl_timeout_kick_threshold', 11], ['brawl_exit_penalty_percent', 101], ['brawl_action_timeout_seconds', '60']]) {
    assert.notEqual(validateRules('texas-holdem', { ...draft, [key]: value }), '', key);
  }
});

test('cash table minimum, maximum and blind relationships remain validated', () => {
  const draft = texas();
  for (const changes of [{ minimum_players: 4, maximum_players: 2 }, { minimum_buy_in: 40, maximum_buy_in: 20 }, { small_blind_percent: 10, big_blind_percent: 5 }]) {
    assert.notEqual(validateRules('texas-holdem', { ...draft, ...changes }), '');
  }
});

test('quote push times reject malformed, duplicate and oversized schedules', () => {
  for (const value of [[], ['10:00', '11:00', '14:00']]) assert.equal(stockPushTimesError(value), '');
  for (const value of [null, ['10:00', '10:00'], ['24:00'], ['10:5'], Array.from({ length: 13 }, (_, i) => `${String(i).padStart(2, '0')}:00`)]) {
    assert.notEqual(stockPushTimesError(value), '');
  }
});

test('close report time matches the server send window', () => {
  for (const value of ['15:10', '15:59', '16:00']) assert.equal(stockReportTimeError(value), '');
  for (const value of ['15:09', '16:01', '09:30', 'bad']) assert.notEqual(stockReportTimeError(value), '');
});

test('stock times normalize pasted hours and separators before saving', () => {
  const normalized = normalizeStockPushTimes(['9:30，10:30', '11:20 13:00；14：00、14:50']);
  assert.equal(JSON.stringify(normalized), JSON.stringify(defaultStockPushTimes));
  assert.equal(stockPushTimesError(normalized), '');
  assert.notEqual(stockPushTimesError(normalizeStockPushTimes(['9:30', '09:30'])), '');
});


test('potion restock validates multiple distinct daily slots', () => {
  const { restockTimesError } = load('src/components/business/phase4Schema.ts');
  assert.equal(restockTimesError(['09:00', '14:00']), '');
  for (const value of [[], ['09:00', '09:00'], ['24:00'], ['9:00']]) assert.notEqual(restockTimesError(value), '');
});

test('API distinguishes activity rejection from version conflict, including proxied JSON', async () => {
  const file = path.resolve(__dirname, '../src/api/client.ts');
  const code = ts.transpileModule(fs.readFileSync(file, 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
  for (const [detail, isVersion] of [[{ detail: 'active_gameplay' }, false], [{ detail: JSON.stringify({ detail: 'active_gameplay' }) }, false], [{ detail: { message: 'configuration version conflict', version: 4 } }, true]]) {
    const module = { exports: {} }, events = [];
    vm.runInNewContext(code, { module, exports: module.exports, Headers, FormData, Blob,
      sessionStorage: { getItem: () => null },
      window: { dispatchEvent: event => events.push(event) },
      CustomEvent: class { constructor(type, options) { this.type = type; this.detail = options.detail; } },
      fetch: async () => ({ ok: false, status: 409, text: async () => JSON.stringify(detail) })
    });
    await assert.rejects(module.exports.api('/api/group-chats/g', { method: 'PATCH', body: {} }), error => {
      assert.equal(error.status, 409);
      assert.equal(error.message.includes('版本冲突'), isVersion);
      if (!isVersion) assert.match(error.message, /进行中的玩法/);
      return true;
    });
    assert.equal(events.length, Number(isVersion));
  }
});


test('decimal stock multipliers save while integer limits remain strict', () => {
  const { validateFields } = load('src/components/business/schema.ts');
  const { stockFields } = load('src/components/business/phase4Schema.ts');
  for (const value of [0, 1.5, 3, 10]) assert.equal(validateFields({volatility_multiplier:value},stockFields),'');
  for (const value of [-1, 10.01, NaN, Infinity, '3', null]) assert.notEqual(validateFields({volatility_multiplier:value},stockFields),'');
  for (const value of [1.5, NaN, Infinity]) assert.notEqual(validateFields({daily_limit:value},stockFields),'');
});


test('tournament escalation and per-mode buy-in controls validate independently', () => {
 const draft={...texas(),brawl_maximum_buy_in:100,deathmatch_maximum_buy_in:100,brawl_blind_increase_hands:3,deathmatch_blind_increase_hands:3};
 assert.equal(validateRules('texas-holdem',draft),'');
 for(const field of ['brawl_blind_increase_hands','deathmatch_blind_increase_hands']) {
   for(const value of [0,101,1.5]) assert.notEqual(validateRules('texas-holdem',{...draft,[field]:value}),'');
 }
 assert.notEqual(validateRules('texas-holdem',{...draft,brawl_minimum_buy_in:101}),'');
});

test('welcome editor offers the same four template variables as the backend', () => {
 const {newcomerFields,relationshipFields}=load('src/components/business/phase4Schema.ts');
 const field=newcomerFields.find(f=>f.key==='welcome_text');
 assert.equal(JSON.stringify(field.variables),JSON.stringify(['{name}','{hours}','{total}','{title}']));
});

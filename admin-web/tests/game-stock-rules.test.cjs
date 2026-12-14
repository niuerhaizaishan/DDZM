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

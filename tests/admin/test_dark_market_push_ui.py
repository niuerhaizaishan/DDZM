"""Run the real market save handler with the default and common time inputs."""
from pathlib import Path
import subprocess


def test_market_push_form_normalizes_times_and_reports_specific_errors():
    script = r'''
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const source = fs.readFileSync(process.argv[2], 'utf8');
const helpers = source.slice(source.indexOf('const DARK_MARKET_DEFAULT_PUSH_TIMES'), source.indexOf('async function openDarkMarketSettingsModal'));
const handler = source.slice(source.indexOf('darkMarketSettingsModal.addEventListener("click"'), source.indexOf('companyLotterySettingsModal.addEventListener("click"'));
async function save(value, group = 'group-1') {
  const values = {
    '#dark-market-enabled': {checked:true}, '#dark-market-push-enabled': {checked:true},
    '#dark-market-push-times': {value}, '#dark-market-group': {value:group},
    '#dark-market-duration': {value:'3'}, '#dark-market-fee': {value:'5'},
    '#dark-market-disclosure-duration-value': {value:'10'}, '#dark-market-disclosure-duration-unit': {value:'minute'},
  };
  let listener; const calls = []; const messages = [];
  const context = {
    darkMarketSettingsModal:{addEventListener:(_event, fn) => {listener = fn;}},
    document:{querySelector:key => values[key], querySelectorAll:() => [{dataset:{darkMarketRankId:'rank-1'},value:'1'}]},
    setResult:(message) => messages.push(message), runMutation:async (_button,_label, fn) => fn(),
    requestGame:async (url, options) => {calls.push({url,body:JSON.parse(options.body)});return {version:2};},
    configurationHeaders:() => ({}), renderDarkMarketSettings:() => {}, closeDarkMarketSettingsModal:() => {},
  };
  vm.createContext(context); vm.runInContext(helpers + handler, context);
  await listener({target:{id:'save-dark-market-settings',closest:() => null}});
  return {calls,messages};
}
(async () => {
  for (const value of ['', '00:00, 08:00, 12:00, 16:00, 20:00', '0点，8点、12点；16点 20点', '0:0\n8:00\n12\n16时\n２０：００'.replaceAll('\\n','\n')]) {
    const result = await save(value);
    assert.equal(result.calls.length,1,JSON.stringify(result.messages));
    assert.deepEqual(result.calls[0].body.push_times,['00:00','08:00','12:00','16:00','20:00']);
    assert(result.messages.some(message => message.includes('已保存')));
  }
  const invalid = await save('25点'); assert.equal(invalid.calls.length,0);
  assert(invalid.messages[0].includes('25点'));
  const noGroup = await save('8点',''); assert.equal(noGroup.calls.length,0);
  assert(noGroup.messages[0].includes('播报群'));
})().catch(error => {console.error(error);process.exitCode=1;});
'''
    path = Path(__file__).resolve().parents[2] / 'src/dzmm_bot/admin/static/admin.js'
    result = subprocess.run(['node', '-', str(path)], input=script, text=True, encoding='utf-8', capture_output=True)
    assert result.returncode == 0, result.stdout + result.stderr

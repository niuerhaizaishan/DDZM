"""Exercise the existing form's load and submit logic without a browser."""
import base64
import json
from pathlib import Path
import subprocess

from dzmm_bot import admin
from dzmm_bot.core.newcomer_config import defaults, task_groups


def test_name_prefix_form_loads_and_saves_lines(tmp_path):
    root = Path(admin.__file__).parent
    source = (root / "static/newcomer.js").read_bytes()
    settings = defaults()
    data = {"settings": {**settings, "version": 0}, "groups": [],
            "task_groups": [{"name": name, "tasks": tasks} for name, tasks in task_groups(settings)],
            "available_routes": settings["routes"]}
    script = tmp_path / "check-form.mjs"
    script.write_text("""
import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
globalThis.crypto ||= webcrypto;
const input = JSON.parse(await new Promise(resolve => {
  let value = ''; process.stdin.on('data', chunk => value += chunk);
  process.stdin.on('end', () => resolve(value));
}));
const controls = new Map();
const root = {
  querySelector(selector) {
    if (!controls.has(selector)) controls.set(selector, {
      value:'', checked:false, disabled:false, hidden:false, listeners:{},
      addEventListener(name, callback) { this.listeners[name] = callback; },
    });
    return controls.get(selector);
  },
  querySelectorAll() { return []; },
};
globalThis.document = {querySelector() { return null; }};
globalThis.sessionStorage = {getItem() { return 'test-token'; }};
const sent = [];
globalThis.fetch = async (url, options = {}) => {
  assert.equal(options.headers['X-Admin-Token'], 'test-token');
  if (options.method === 'POST') {
    assert.equal(url, '/api/game/newcomer/settings');
    assert.equal(options.headers['If-Match'], '0');
    sent.push(JSON.parse(options.body));
  }
  const body = url === '/api/auth/me' ? {role:'super_admin'}
    : url.includes('/players?') ? {items:[], has_more:false}
    : url.endsWith('/outages') ? {items:[]} : input.data;
  return {ok:true, json:async () => body};
};
const {mountNewcomer} = await import('data:text/javascript;base64,' + input.source);
await mountNewcomer(root);
const field = root.querySelector('#blocked_name_prefixes');
assert.equal(field.value, '游客\\n用户\\nDZMM\\nu26');
async function submit(value) {
  field.value = value;
  root.querySelector('#settings-form').listeners.submit({
    preventDefault() {}, submitter:{disabled:false},
  });
  await new Promise(resolve => setImmediate(resolve));
}
await submit('  测试  \\r\\n\\r\\n机器人\\n DzMm ');
assert.deepEqual(sent[0].blocked_name_prefixes, ['测试','机器人','DzMm']);
await submit(' \\n\\n');
assert.deepEqual(sent[1].blocked_name_prefixes, []);
""", encoding="utf-8")
    subprocess.run(["node", str(script)], input=json.dumps({
        "source": base64.b64encode(source).decode(), "data": data,
    }), encoding="utf-8", check=True, capture_output=True, timeout=15)

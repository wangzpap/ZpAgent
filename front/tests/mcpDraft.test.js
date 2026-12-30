import { test } from 'node:test'
import assert from 'node:assert/strict'
import { toRows, fromRows, switchTransport, credentialTargets, parseDraft } from '../src/components/settings/mcpDraft.js'

const example = { mcpServers: {
  a: { transport: 'stdio', command: 'demo', args: ['a b', '', 'c'], env: { K: '******' } },
  b: { transport: 'sse', url: 'https://example.org', headers: { K: '******' }, timeout: 8 },
} }

test('跨服务编辑及命令与地址变化提示', () => {
  const rows = toRows(example)
  assert.deepEqual(fromRows(rows), example)
  rows[0].config.command = 'other'
  rows[1].config.url = 'https://example.com'
  assert.deepEqual(credentialTargets(fromRows(rows), example), ['a', 'b'])
  rows[0].credentials.splice(0)
  rows[1].credentials[0].value = 'new'
  assert.deepEqual(credentialTargets(fromRows(rows), example), [])
  assert.equal(example.mcpServers.b.headers.K, '******')
})

test('重名和重复键不覆盖，切换协议不残留凭据和命令', () => {
  const rows = toRows(example)
  assert.throws(() => fromRows([...rows, rows[0]]), /名称重复/)
  rows[0].credentials.push({ key: 'K', value: 'v' })
  assert.throws(() => fromRows(rows), /键名重复/)
  switchTransport(rows[0], 'sse')
  switchTransport(rows[1], 'websocket')
  assert.deepEqual(fromRows(rows).mcpServers.a, { transport: 'sse', url: '' })
  assert.deepEqual(fromRows(rows).mcpServers.b, { transport: 'websocket', url: 'https://example.org', timeout: 8 })
})

test('JSON 原文检测重复键，含转义和字符串内的标点', () => {
  assert.throws(() => parseDraft('{"timeout":1e500}'), /数值/)
  assert.throws(() => parseDraft('{"a":{}, "\\u0061": {}}'), /重复/)
  assert.throws(() => parseDraft('{"a":{"env":{"X":"a","X":"b"}}}'), /重复/)
  assert.throws(() => parseDraft('{\n  "a": }'), /第 2 行/)
  const valid = [{ a: '}", "a":{' }, { a: 'x' }]
  assert.deepEqual(parseDraft(JSON.stringify(valid)), valid)
  const text = JSON.stringify(example)
  assert.deepEqual(fromRows(toRows(parseDraft(text))), example)
})

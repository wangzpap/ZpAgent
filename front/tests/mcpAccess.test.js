import test from 'node:test'
import assert from 'node:assert/strict'
import { checkMcpAccess } from '../mcpAccess.js'

function check({ peer = '127.0.0.1', url = '/api/config/mcp', method = 'POST', headers } = {}) {
  const req = {
    url, method, socket: { remoteAddress: peer },
    headers: { host: 'localhost:5173', origin: 'http://localhost:5173', ...headers },
  }
  let result
  checkMcpAccess(req, {
    writeHead: code => assert.equal(code, 200),
    end: raw => { result = JSON.parse(raw) },
  }, () => { result = req })
  return result
}

test('MCP 代理仅接受本机可信来源，并清除转发头', () => {
  for (const peer of ['127.0.0.1', '::1', '::ffff:127.0.0.1']) {
    const headers = { 'x-forwarded-for': '192.0.2.8', forwarded: 'for=host' }
    assert.deepEqual(check({ peer, headers }).headers, {
      host: 'localhost:5173', origin: 'http://localhost:5173',
    })
  }
  assert.ok(check({ method: 'GET', headers: { origin: undefined, 'sec-fetch-site': 'same-origin' } }).headers)
  for (const headers of [{ origin: 'null' }, { origin: undefined }, { host: 'example.org' },
    { origin: 'http://localhost:5000' }]) {
    assert.equal(check({ headers }).code, 403)
  }
})

test('拒绝外部连接的等价路径，其他 API 不变', () => {
  const options = { peer: '::ffff:192.0.2.8', headers: { 'x-forwarded-for': '127.0.0.1' } }
  for (const url of ['/api/config/mcp?test=1', '/api/config/%6dcp', '/api//config/mcp/', '/api/config%2fmcp', '/api/./config/mcp']) {
    assert.equal(check({ ...options, url }).code, 403)
  }
  assert.equal(check({ ...options, url: '/api/tools' }).headers['x-forwarded-for'], '127.0.0.1')
})

import test from 'node:test'
import assert from 'node:assert/strict'
import { fetchMcpConfig, saveMcpConfig } from '../src/api/index.js'

test('请求保留配置、报告和校验错误', async t => {
  const data = { mcpServers: {} }
  const errors = [{ path: ['mcpServers', 'a', 'args', 1], message: '必须是字符串' }]
  const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json({
    code: 0, data, extra: { tool_counts: {} },
  }))
  assert.deepEqual((await fetchMcpConfig()).data, data)
  fetch.mock.mockImplementationOnce(async () => Response.json({ code: 0, data, extra: { applied: true } }))
  assert.equal((await saveMcpConfig(data)).extra.applied, true)
  const [path, options] = fetch.mock.calls[1].arguments
  assert.equal(path, '/api/config/mcp')
  assert.deepEqual(JSON.parse(options.body), data)
  fetch.mock.mockImplementationOnce(async () => Response.json({ code: 422, msg: '请检查', data: { errors } }))
  await assert.rejects(saveMcpConfig({}), { message: '请检查', code: 422, errors })
})

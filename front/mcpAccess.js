// 在 Vite 改写 Host、使用本机连接转发之前检查原始请求。
import { BlockList, isIP } from 'node:net'

const loopback = new BlockList()
loopback.addSubnet('127.0.0.0', 8, 'ipv4')
loopback.addAddress('::1', 'ipv6')
const local = ['localhost', '127.0.0.1', '[::1]']
const hosts = new Set(local.map(host => host + ':5173'))
const origins = new Set(local.flatMap(host => [
  'http://' + host + ':5173', 'http://' + host + ':8000',
]))

function isMcpConfig(url) {
  try {
    const path = decodeURIComponent(new URL(url, 'http://localhost').pathname).replace(/\/{2,}/g, '/')
    return /^\/api\/config\/mcp\/?$/.test(path)
  } catch {
    return false
  }
}

export function checkMcpAccess(req, res, next) {
  if (!isMcpConfig(req.url)) return next()
  const peer = req.socket.remoteAddress
  const { host, origin } = req.headers
  const sourceAllowed = origin === undefined
    ? req.method === 'GET' && req.headers['sec-fetch-site'] === 'same-origin'
    : origins.has(origin)
  if (!isIP(peer) || !loopback.check(peer, isIP(peer) === 6 ? 'ipv6' : 'ipv4')
      || !hosts.has(host?.toLowerCase()) || !sourceAllowed) {
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' })
    res.end(JSON.stringify({
      code: 403, msg: '请从本机打开设置以管理 MCP 服务', data: null, extra: null,
    }))
    return
  }
  for (const key of Object.keys(req.headers)) {
    if (key === 'forwarded' || key.startsWith('x-forwarded-')) delete req.headers[key]
  }
  next()
}

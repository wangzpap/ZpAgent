// 表单使用行数组，避免编辑中的空名称和重名互相覆盖。
export const transports = ['streamable_http', 'sse', 'stdio', 'websocket']
export function credentialGroup(transport) {
  if (transport === 'stdio') return 'env'
  if (transport === 'sse' || transport === 'streamable_http') return 'headers'
}

const connectionKeys = ['url', 'command', 'args', 'env', 'headers']
const record = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const unchanged = value => value === '' || value === '******'

function invalid(path, message) {
  const error = new Error(message)
  error.errors = [{ path, message }]
  throw error
}

export function toRows(data) {
  if (!record(data) || !record(data.mcpServers) || Object.keys(data).length !== 1) {
    invalid([], '请提交只含 mcpServers 对象的配置')
  }
  return Object.entries(data.mcpServers).map(([name, item]) => {
    const path = ['mcpServers', name]
    if (!record(item)) invalid(path, '服务配置必须是对象')
    const config = { ...item }
    const group = credentialGroup(config.transport)
    const credentials = []
    if (group && Object.hasOwn(config, group)) {
      if (!record(config[group])) invalid([...path, group], '凭据必须是键值对象')
      for (const [key, value] of Object.entries(config[group])) {
        if (typeof value !== 'string') invalid([...path, group, key], '凭据必须是字符串')
        credentials.push({ key, value })
      }
      delete config[group]
    }
    if (config.transport === 'stdio') {
      if (!Object.hasOwn(config, 'args')) config.args = []
      if (!Array.isArray(config.args) || config.args.some(arg => typeof arg !== 'string')) {
        invalid([...path, 'args'], '启动参数必须是字符串数组')
      }
    }
    return { name, config, credentials, hadGroup: group && Object.hasOwn(item, group) }
  })
}

export function fromRows(rows) {
  const servers = new Map()
  for (const { name, config, credentials, hadGroup } of rows) {
    const path = ['mcpServers', name]
    if (!name.trim()) invalid(path, '请填写服务名称')
    if (servers.has(name)) invalid(path, '服务名称重复')
    const server = { ...config }
    const group = credentialGroup(server.transport)
    if (group && (hadGroup || credentials.length)) {
      const entries = new Map()
      for (const { key, value } of credentials) {
        if (!key.trim()) invalid([...path, group], '请填写凭据键名')
        if (entries.has(key)) invalid([...path, group, key], '凭据键名重复')
        entries.set(key, value)
      }
      server[group] = Object.fromEntries(entries)
    }
    servers.set(name, server)
  }
  return { mcpServers: Object.fromEntries(servers) }
}

export function switchTransport(row, next) {
  const group = credentialGroup(next)
  const config = row.config
  if (group !== credentialGroup(config.transport)) {
    row.credentials = []
    row.hadGroup = false
  }
  const keep = next === 'stdio' ? ['command', 'args'] : ['url']
  for (const key of connectionKeys) {
    if (!keep.includes(key)) delete config[key]
  }
  config.transport = next
  if (next === 'stdio') {
    config.command ??= ''
    config.args ??= []
  } else {
    config.url ??= ''
  }
}

export function credentialTargets(data, original) {
  if (!record(data?.mcpServers)) return []
  return Object.entries(data.mcpServers).filter(([name, config]) => {
    const old = original.mcpServers[name]
    if (!old || !record(config)) return false
    const group = credentialGroup(config.transport)
    if (!group || !record(config[group])) return false
    const reusing = Object.entries(config[group]).some(([key, value]) =>
      unchanged(value) && Object.hasOwn(old[group] ?? {}, key))
    return reusing && ['url', 'command', 'args', 'transport', 'cwd'].some(key =>
      JSON.stringify(config[key]) !== JSON.stringify(old[key]))
  }).map(([name]) => name)
}

// 语法交给原生解析器。另从原文扫描对象键，避免解析时同名键只剩最后一个。
// 先匹配完整字符串（含转义），字符串内部的括号、冒号不参与栈操作。
export function parseDraft(source) {
  let data
  try {
    data = JSON.parse(source, (key, value) => {
      if (typeof value === 'number' && !Number.isFinite(value)) invalid([], '数值超出可用范围')
      return value
    })
  } catch (e) {
    if (e.errors) throw e
    const position = e.message.match(/position (\d+)/)?.[1]
    const lines = source.slice(0, Number(position ?? source.length)).split('\n')
    invalid([], 'JSON 格式错误，请检查第 ' + lines.length + ' 行第 ' + (lines.at(-1).length + 1) + ' 列')
  }
  const objects = []
  for (const match of source.matchAll(/"(?:\\.|[^"\\])*"|[{}]/g)) {
    const token = match[0]
    if (token === '{') objects.push(new Set())
    else if (token === '}') objects.pop()
    else if (/^\s*:/.test(source.slice(match.index + token.length))) {
      const key = JSON.parse(token)
      const keys = objects.at(-1)
      if (keys.has(key)) {
        const line = source.slice(0, match.index).split('\n').length
        invalid([], '第 ' + line + ' 行有重复的键名「' + key + '」')
      }
      keys.add(key)
    }
  }
  return data
}

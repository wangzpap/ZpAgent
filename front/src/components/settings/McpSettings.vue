<template>
  <section ref="panel" class="mcp" aria-label="MCP 服务">
    <div v-if="!ready" class="empty" role="status">
      <template v-if="loadError">
        <strong>无法读取 MCP 配置</strong>
        <p>{{ loadError }}</p>
        <button @click="load">重新读取</button>
      </template>
      <span v-else>正在读取 MCP 配置…</span>
    </div>
    <fieldset v-else :disabled="saving" @input="edited">
      <header class="toolbar">
        <div class="modes" role="group" aria-label="编辑方式">
          <button :aria-pressed="!jsonMode" @click="changeMode(false)">表单</button>
          <button :aria-pressed="jsonMode" @click="changeMode(true)">JSON</button>
        </div>
        <button v-if="!jsonMode" @click="addServer">＋ 新增服务</button>
      </header>

      <div v-if="errors.length" class="notice failure" role="alert">
        <p v-for="(error, i) in errors" :key="i">
          <b v-if="error.path.length">{{ error.path.join(' › ') }}</b> {{ error.message }}
        </p>
      </div>
      <div v-else-if="report" class="notice" :class="{ warning: !report.applied || failures }" role="status">
        <strong v-if="!report.applied">配置已保存，工具未更新，请在工具选择器手动刷新</strong>
        <template v-else>
          <strong>配置已保存 · 已加载 {{ report.loaded }} 个工具{{ failures ? ' · ' + failures + ' 台服务失败' : '' }}</strong>
          <div class="results">
            <span v-for="r in report.servers" :key="r.server_name" :class="{ failed: r.status === 'error' }">
              {{ r.server_name }} · {{ r.error || '成功加载 ' + r.tool_count + ' 个工具' }}
            </span>
          </div>
        </template>
      </div>

      <template v-if="jsonMode">
        <textarea v-model="source" aria-label="MCP 配置 JSON" spellcheck="false" autocomplete="off" />
        <p class="hint">编辑完整的 mcpServers。保存会启动配置的本机进程。新凭据在 JSON 中可见，保存后会重新隐藏。</p>
      </template>
      <div v-else-if="!rows.length" class="empty">
        <svg width="48" height="48" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <rect x="6" y="6" width="36" height="14" rx="4"/>
          <rect x="6" y="27" width="36" height="14" rx="4"/>
          <path d="M12 13h3m-3 21h3m13-21h8m-8 21h8"/>
        </svg>
        <strong>{{ hadServers ? '保存后将移除所有 MCP 服务' : '还没有 MCP 服务' }}</strong>
        <p>添加本机进程或远程服务，保存后即可在对话中选择工具。</p>
      </div>
      <div v-else class="editor">
        <nav class="servers" aria-label="服务列表">
          <button v-for="(row, i) in rows" :key="i" :class="{ selected: index === i }"
                  :title="row.name" :aria-pressed="index === i" @click="index = i">
            <b>{{ row.name || '未命名服务' }}</b>
            <span>{{ row.config.transport || '待配置' }} · {{ counts.get(row.name) ?? 0 }} 个工具</span>
          </button>
        </nav>
        <div v-if="current" :key="index" class="fields">
          <div class="pair">
            <label>服务名称<input ref="nameInput" v-model="current.name" placeholder="例如 文档检索" autocomplete="off"></label>
            <label>连接方式
              <select aria-label="连接方式" :value="current.config.transport" @change="changeTransport">
                <option v-for="type in transports" :key="type" :value="type">{{ type }}</option>
              </select>
            </label>
          </div>
          <template v-if="current.config.transport === 'stdio'">
            <label>启动命令<input v-model="current.config.command" placeholder="例如 python3" spellcheck="false"></label>
            <p class="hint warn">保存时会启动本机进程，请仅使用可信命令。</p>
            <div class="line"><b>启动参数</b><button @click="current.config.args.push(''); edited()">＋ 添加参数</button></div>
            <div v-for="(_, i) in current.config.args" :key="i" class="line">
              <input v-model="current.config.args[i]" :aria-label="'参数 ' + (i + 1)" placeholder="每行一个参数">
              <button :aria-label="'删除参数 ' + (i + 1)" @click="current.config.args.splice(i, 1); edited()">×</button>
            </div>
          </template>
          <label v-else>服务地址
            <input v-model="current.config.url" spellcheck="false"
                   :placeholder="current.config.transport === 'websocket' ? 'wss://example.org/mcp' : 'https://example.org/mcp'">
          </label>
          <template v-if="group">
            <div class="line">
              <b>{{ group === 'env' ? '环境变量' : '请求头' }}</b>
              <button @click="current.credentials.push({ key: '', value: '' }); edited()">＋ 添加键值</button>
            </div>
            <div v-for="(entry, i) in current.credentials" :key="i" class="line">
              <input v-model="entry.key" :aria-label="'键名 ' + (i + 1)" :placeholder="group === 'env' ? 'API_KEY' : 'Authorization'">
              <input v-model="entry.value" type="password" :aria-label="'凭据值 ' + (i + 1)" placeholder="值" autocomplete="new-password">
              <button :aria-label="'删除凭据 ' + (i + 1)" @click="current.credentials.splice(i, 1); edited()">×</button>
            </div>
            <p class="hint">保留掩码或留空可沿用原值。删除整行可移除凭据，服务改名后需重新填写。</p>
          </template>
          <button class="delete" @click="removeServer">删除服务</button>
        </div>
      </div>
      <p v-if="jsonMode || rows.length" class="hint foot">凭据以明文保存在本机。仅 env 和 headers 的值会脱敏，请勿在地址或参数中填写密钥。</p>
    </fieldset>
    <ConfirmDialog :visible="!!confirmation" :title="confirmation?.title" :message="confirmation?.message"
                   confirm-text="继续" @confirm="confirm" @cancel="confirmation = null" />
  </section>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import ConfirmDialog from '../ConfirmDialog.vue'
import { fetchMcpConfig, saveMcpConfig } from '../../api/index.js'
import { credentialGroup, credentialTargets, fromRows, parseDraft, switchTransport, toRows, transports } from './mcpDraft'

const props = defineProps({ active: Boolean })
const emit = defineEmits(['saving', 'tools-changed'])
const ready = ref(false)
const loading = ref(false)
const loadError = ref('')
const saving = ref(false)
const rows = ref([])
const counts = ref(new Map())
const index = ref(0)
const current = computed(() => rows.value[index.value])
const group = computed(() => credentialGroup(current.value?.config.transport))
const jsonMode = ref(false)
const source = ref('')
const errors = ref([])
const report = ref(null)
const failures = computed(() => report.value?.servers?.filter(r => r.status === 'error').length)
const confirmation = ref(null)
const panel = ref(null)
const nameInput = ref(null)
const hadServers = ref(false)
let original

function edited() {
  errors.value = []
  report.value = null
}

function showError(error) {
  errors.value = error.errors?.length ? error.errors : [{ path: [], message: error.message }]
  const name = errors.value[0].path[1]
  const i = rows.value.findIndex(row => row.name === name)
  if (i !== -1 && current.value?.name !== name) index.value = i
  panel.value?.parentElement?.scrollTo(0, 0)
}

function setConfig(data) {
  original = data
  hadServers.value = Object.keys(data.mcpServers).length > 0
  source.value = JSON.stringify(data, null, 2)
  try {
    rows.value = toRows(JSON.parse(source.value))
    index.value = Math.min(index.value, Math.max(0, rows.value.length - 1))
  } catch (error) {
    // 手工编辑产生的非标准配置仍可在 JSON 中修正。
    jsonMode.value = true
    showError(error)
  }
}

async function load() {
  if (loading.value || ready.value) return
  loading.value = true
  loadError.value = ''
  try {
    const { data, extra } = await fetchMcpConfig()
    setConfig(data)
    counts.value = new Map(Object.entries(extra.tool_counts))
    ready.value = true
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch(() => props.active, value => { if (value) load() }, { immediate: true })

function confirm() {
  const action = confirmation.value.action
  confirmation.value = null
  action()
}

function changeMode(next) {
  if (jsonMode.value === next) return
  try {
    if (next) source.value = JSON.stringify(fromRows(rows.value), null, 2)
    else {
      rows.value = toRows(parseDraft(source.value))
      index.value = 0
    }
    errors.value = []
    jsonMode.value = next
  } catch (e) {
    showError(e)
  }
}

function addServer() {
  edited()
  rows.value.push(...toRows({ mcpServers: { '': { transport: 'streamable_http', url: '' } } }))
  index.value = rows.value.length - 1
  nextTick(() => nameInput.value?.focus())
}

function removeServer() {
  confirmation.value = {
    title: '删除服务',
    message: '从草稿中删除「' + (current.value.name || '未命名服务') + '」？保存后才会生效。',
    action() {
      edited()
      rows.value.splice(index.value, 1)
      index.value = Math.max(0, index.value - 1)
    },
  }
}

function changeTransport(event) {
  const next = event.target.value
  const previous = current.value.config.transport
  const action = () => { switchTransport(current.value, next); edited() }
  if (['sse', 'streamable_http'].includes(previous) && ['sse', 'streamable_http'].includes(next)) {
    return action()
  }
  event.target.value = previous
  confirmation.value = {
    title: '切换连接方式',
    message: '切换到 ' + next + ' 会移除不适用的连接字段和凭据。是否继续？',
    action,
  }
}

function save() {
  if (!ready.value || saving.value || confirmation.value) return
  try {
    const data = jsonMode.value ? parseDraft(source.value) : fromRows(rows.value)
    // 仅在切换到表单时要求可转换。提交时由后端统一报告所有服务的字段错误。
    const targets = credentialTargets(data, original)
    if (targets.length) {
      confirmation.value = {
        title: '确认沿用凭据',
        message: '「' + targets.join('、') + '」的连接目标已变更。保存后原凭据将提供给新目标，是否继续？',
        action: () => submit(data),
      }
      return
    }
    return submit(data)
  } catch (error) {
    showError(error)
  }
}

async function submit(data) {
  saving.value = true
  emit('saving', true)
  edited()
  try {
    const result = await saveMcpConfig(data)
    setConfig(result.data)
    report.value = result.extra
    if (report.value.applied) {
      counts.value = new Map(report.value.servers.map(r => [r.server_name, r.tool_count]))
      emit('tools-changed')
    }
    panel.value.parentElement.scrollTop = 0
  } catch (error) {
    showError(error)
  } finally {
    saving.value = false
    emit('saving', false)
  }
}

defineExpose({ save, ready })
</script>

<style scoped>
.mcp { color: var(--text-primary); font-size: 13px; line-height: 1.55; }
button, input, select, textarea { font: inherit; color: inherit; }
button {
  border-radius: var(--radius-xxs);
  border: 1px solid var(--border-light);
  padding: 6px 10px;
  background: var(--bg-hover);
  cursor: pointer;
}
button:hover { color: var(--accent-hover); border-color: var(--border-accent); }
button:focus-visible, input:focus, select:focus, textarea:focus { outline: 1px solid var(--accent); }
.toolbar { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; gap: 8px; }
.toolbar strong { font-size: 15px; }
.toolbar span { color: var(--text-secondary); margin-left: 4px; font-size: 12px; }
.toolbar > button { background: var(--accent-dim); color: var(--accent); border-color: var(--border-accent); }
.empty { display: grid; justify-items: center; gap: 10px; padding: 85px 8px; text-align: center; }
.empty svg { color: var(--accent); margin-bottom: 5px; }
.empty strong { font-size: 15px; }
.empty p { color: var(--text-secondary); }
.editor { display: grid; grid-template-columns: 170px minmax(0, 1fr); gap: 18px; }
.servers { display: flex; flex-direction: column; gap: 5px; }
.servers button { text-align: left; background: transparent; border-color: transparent; min-width: 0; }
.servers button:hover { background: var(--bg-hover); }
.servers .selected { background: var(--accent-dim); color: var(--accent); border-color: var(--border-accent); }
.servers b, .servers span { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.servers span { font-size: 11px; color: var(--text-secondary); }
@media (max-width: 600px) {
  .editor { grid-template-columns: minmax(0, 1fr); }
  .servers { flex-direction: row; overflow-x: auto; }
  .servers button { flex: none; max-width: 160px; }
}
fieldset { min-width: 0; border: 0; padding: 0; }
fieldset:disabled { opacity: .7; }
.modes { display: flex; background: var(--bg-base); padding: 3px; border-radius: var(--radius-xs); }
.modes button { background: transparent; color: var(--text-secondary); border: 0; padding: 5px 16px; }
.modes [aria-pressed=true] { color: var(--accent); background: var(--bg-elevated); }
.fields { display: flex; flex-direction: column; gap: 12px; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
label { display: grid; gap: 6px; min-width: 0; font-weight: 550; }
input, select, textarea {
  width: 100%; min-width: 0; padding: 8px 10px; border-radius: var(--radius-xxs);
  background: var(--bg-main); border: 1px solid var(--border-light); font-weight: 400;
}
select { color-scheme: dark; }
textarea { resize: vertical; min-height: 240px; height: 290px; font: 13px/1.6 var(--font-mono); }
.line { display: flex; align-items: center; justify-content: space-between; gap: 7px; }
.line button, .delete { background: none; padding: 4px 8px; font-size: 12px; }
.line button { color: var(--accent); }
.line input ~ button { color: var(--text-secondary); font-size: 17px; }
.line input ~ button:hover, .delete { align-self: flex-start; color: var(--danger); }
.hint { font-size: 12px; color: var(--text-secondary); }
.warn { color: var(--accent); }
.foot { margin-top: 18px; border-top: 1px solid var(--border-light); padding-top: 12px; }
.notice {
  color: var(--success); background: rgba(74, 222, 128, .08); padding: 10px 12px;
  border-radius: var(--radius-xs); margin-bottom: 14px; overflow-wrap: anywhere;
  max-height: 145px; overflow-y: auto;
}
.notice.warning { color: var(--accent); background: var(--accent-dim); }
.notice.failure { background: var(--danger-dim); }
.results { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 3px; font-size: 12px; color: var(--text-primary); }
.failure, .failed { color: #ffa5a5; }
</style>

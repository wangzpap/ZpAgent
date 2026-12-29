<template>
  <main class="metrics" aria-labelledby="metrics-title">
    <div class="sheet">
      <header>
        <div>
          <button v-if="selected" class="back" @click="selected = null">← 工具调用统计</button>
          <h1 id="metrics-title">{{ selected?.display_name || '工具调用统计' }}</h1>
          <p v-if="selected">{{ selected.server || '内置工具' }} · {{ selected.name }}</p>
        </div>
      </header>
      <div class="toolbar">
        <div class="periods" aria-label="时间范围">
          <button v-for="[value, label] in periods" :key="value" :aria-pressed="hours === value"
                  @click="hours = value">{{ label }}</button>
        </div>
        <label v-if="selected" class="failed-filter">
          <input v-model="failedOnly" type="checkbox">只看失败
        </label>
        <button class="refresh" @click="revision++">↻ 刷新</button>
      </div>

      <div v-if="error" role="alert" class="notice">加载失败 · {{ error }}</div>
      <div v-else-if="loading" role="status" class="notice">正在读取调用记录…</div>
      <template v-else-if="!selected">
        <div class="cards">
          <div><span>总调用次数</span><strong>{{ totals.calls.toLocaleString() }}</strong></div>
          <div><span>调用成功率</span><strong class="green">{{ rate(totals) }}</strong></div>
          <div><span>失败次数</span><strong :class="{ red: totals.failures }">{{ totals.failures }}</strong></div>
        </div>
        <div class="list-head"><h3>工具明细</h3>
          <div class="filters">
            <select v-model="source" aria-label="工具来源"><option :value="null">全部来源</option>
              <option value="">内置工具</option><option v-for="s in servers" :key="s" :value="s">MCP · {{ s }}</option>
            </select>
            <select v-model="sort" aria-label="排序指标"><option value="calls">按调用次数</option>
              <option value="failures">按失败次数</option><option value="p95_ms">按 P95 耗时</option></select>
          </div>
        </div>
        <div class="scroll"><table><thead><tr><th>工具 / 来源</th><th>调用</th><th>失败</th><th>成功率</th><th>平均耗时</th><th>P95 耗时</th></tr></thead>
          <tbody><tr v-for="tool in visible" :key="JSON.stringify([tool.server, tool.name])">
            <td><button class="tool" @click="selected = tool">{{ tool.display_name }} <span>↗</span></button>
              <small>{{ tool.server ? 'MCP · ' + tool.server : '内置工具' }} · {{ tool.name }}</small></td>
            <td>{{ tool.calls }}</td><td :class="{ red: tool.failures }">{{ tool.failures }}</td>
            <td>{{ rate(tool) }}</td><td>{{ latency(tool.average_ms) }}</td><td>{{ latency(tool.p95_ms) }}</td>
          </tr></tbody></table></div>
        <p v-if="!visible.length || !totals.calls" class="notice">此范围内暂无调用记录</p>
      </template>

      <template v-else>
        <div class="list-head"><h3>调用记录</h3><span>最近执行优先</span></div>
        <div class="scroll"><table><thead><tr><th>开始时间</th><th>结果</th><th>执行耗时</th><th>错误类型</th></tr></thead>
          <tbody><tr v-for="run in history.items" :key="run.run_id"><td>{{ date(run.started_at) }}</td>
            <td><span class="status" :class="run.status">{{ labels[run.status] }}</span></td>
            <td>{{ latency(run.duration_ms) }}</td><td>{{ run.error_type || '—' }}</td>
          </tr></tbody></table></div>
        <p v-if="!history.items.length" class="notice">{{ failedOnly ? '此范围内暂无失败记录' : '此范围内暂无调用记录' }}</p>
        <div class="pager"><button :disabled="!page" @click="page--">上一页</button>
          <span>第 {{ page + 1 }} 页</span><button :disabled="!history.has_more" @click="page++">下一页</button></div>
      </template>
    </div>
  </main>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { fetchToolMetrics, fetchToolRuns } from '../api/index.js'

const periods = [[24, '24 小时'], [168, '7 天'], [720, '30 天']]
const labels = { success: '成功', failed: '失败', cancelled: '已取消', unconfirmed: '结果待确认' }
const hours = ref(24), page = ref(0), revision = ref(0)
const selected = ref(null), source = ref(null), sort = ref('calls')
const failedOnly = ref(false)
const tools = ref([]), history = ref({ items: [], has_more: false })
const loading = ref(true), error = ref('')
watch(selected, () => { failedOnly.value = false }, { flush: 'sync' })
watch([hours, selected, failedOnly], () => { page.value = 0 }, { flush: 'sync' })
watch([hours, selected, page, revision, failedOnly], async (_, __, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  loading.value = true
  error.value = ''
  try {
    if (selected.value) {
      const data = await fetchToolRuns(selected.value, hours.value, page.value * 25, failedOnly.value)
      if (active) history.value = data
    } else {
      const data = await fetchToolMetrics(hours.value)
      if (active) tools.value = data
    }
  } catch (e) {
    if (active) error.value = e.message
  } finally {
    if (active) loading.value = false
  }
}, { immediate: true })
const servers = computed(() => [...new Set(tools.value.map(t => t.server).filter(Boolean))].sort())
const visible = computed(() => tools.value.filter(t => source.value === null || t.server === source.value)
  .sort((a, b) => (b[sort.value] ?? -1) - (a[sort.value] ?? -1) || a.name.localeCompare(b.name)))
const totals = computed(() => visible.value.reduce((sum, t) => ({
  calls: sum.calls + t.calls, failures: sum.failures + t.failures, successes: sum.successes + t.successes
}), { calls: 0, failures: 0, successes: 0 }))
function rate(t) {
  const finished = t.successes + t.failures
  return finished ? (100 * t.successes / finished).toFixed(1) + '%' : '—'
}
function latency(ms) {
  if (ms == null) return '—'
  return ms >= 1000 ? (ms / 1000).toFixed(2) + ' s' : ms.toFixed(1) + ' ms'
}
const date = seconds => new Date(seconds * 1000).toLocaleString('zh-CN', { hour12: false })
</script>

<style scoped>
.metrics {
  flex: 1; min-height: 0; overflow: auto; color-scheme: dark;
  background: radial-gradient(ellipse at top right, #33302a55, transparent 60%), var(--bg-main);
}
.sheet { max-width: 1200px; margin: 0 auto; padding: clamp(20px, 4vw, 56px) clamp(16px, 4vw, 48px); }
header,.toolbar,.list-head,.pager,.filters { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
header { align-items: flex-start; }
h1 { font-size: clamp(23px, 3vw, 30px); letter-spacing: -.04em; }
header p,.list-head span,.pager span { margin-top: 6px; font-size: 13px; color: var(--text-secondary); }
button,select { color: inherit; font: inherit; font-size: 13px; cursor: pointer; }
button { border: 0; background: transparent; }
button:focus-visible,select:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.refresh,.pager button,select { background: var(--bg-card); border: 1px solid var(--border-light); border-radius: 8px; padding: 7px 11px; }
.toolbar { margin: 26px 0 18px; flex-wrap: wrap; }
.failed-filter { margin-left: auto; display: inline-flex; align-items: center; gap: 6px; cursor: pointer; font-size: 13px; }
.failed-filter input { accent-color: var(--accent); }
.periods { display: flex; padding: 3px; background: var(--bg-base); border-radius: 9px; }
.periods button { padding: 6px 12px; color: var(--text-secondary); border-radius: 6px; }
.periods [aria-pressed=true] { color: var(--accent); background: var(--bg-elevated); }
.cards { display: grid; grid-template-columns: repeat(3,1fr); gap: 12px; }
.cards > div { background: var(--bg-card); border: 1px solid var(--border-light); border-radius: 12px; padding: 16px; }
.cards span,small { display: block; font-size: 12px; color: var(--text-secondary); }
.cards strong { display: block; margin-top: 7px; font: 600 clamp(21px, 3vw, 32px) var(--font-mono); }
.green,.success { color: #87d7ad; } .red,.failed { color: #ff9999; }
.list-head { margin: 26px 0 12px; flex-wrap: wrap; } h3 { font-size: 16px; }
.scroll { overflow-x: auto; border: 1px solid var(--border-light); border-radius: 12px; }
table { width: 100%; border-collapse: collapse; font-size: 13px; text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
th,td { padding: 13px 12px; } th { background: var(--bg-card); color: var(--text-secondary); font-weight: 500; }
td { border-top: 1px solid var(--border-light); } th:first-child,td:first-child { text-align: left; }
.tool,.back { color: var(--accent); } .tool { font-size: 14px; font-weight: 600; }
.tool:hover,.back:hover { text-decoration: underline; } .back { margin-bottom: 10px; }
small { margin-top: 4px; font-size: 11px; } .notice { text-align: center; padding: 22px; color: var(--text-secondary); }
.pager { justify-content: flex-end; margin-top: 15px; } button:disabled { opacity: .4; cursor: default; }
.status { border: 1px solid currentColor; border-radius: 20px; padding: 2px 8px; }
@media (max-width: 540px) { .cards { gap: 5px; } .cards > div { padding: 9px; } .filters { flex-wrap: wrap; } }
</style>

<template>
  <section class="rescue-release-panel" data-testid="rescue-release-panel">
    <header class="rrp-head">
      <div>
        <h3>放归前检测核验闸门</h3>
        <p class="rrp-desc">
          值班医生确认放归前，这里展示该个体的遗传样本由哪个检测组真实接收、是否为本次核验留下检测结果与合格核验。
          未验收样本或缺封签样本、无权组的确认都不能解除拦截。
        </p>
      </div>
      <RouterLink class="btn rrp-link" to="/sample-transfer" data-testid="open-sample-transfer">
        进入样本检测转交页 →
      </RouterLink>
    </header>

    <div v-if="errorMsg" class="error-text">{{ errorMsg }}</div>

    <!-- 按具体个体追溯最终接收方 -->
    <div class="rrp-trace">
      <label>
        <span>按救护个体查询试样最终接收方</span>
        <input v-model="traceIndividual" data-testid="rescue-trace-input" placeholder="如 丹顶鹤#ZL023"
               @keyup.enter="loadTrace" />
      </label>
      <button class="btn" type="button" data-testid="rescue-trace-btn" @click="loadTrace">追溯</button>
      <button class="btn ghost" type="button" @click="traceIndividual = '丹顶鹤#ZL023'; loadTrace()">丹顶鹤#ZL023</button>
      <div v-if="trace" class="rrp-trace-result" data-testid="rescue-trace-result">
        <template v-if="trace.final_receiver">
          <span class="rrp-trace-label">最终接收：</span>
          <strong data-testid="rescue-trace-final-group">{{ trace.final_receiver.owner_name }}</strong>
          <span>（{{ trace.final_receiver.owner_bench }}）</span>
          <span class="rrp-trace-meta">
            样本 {{ trace.final_receiver.sample_code }} ·
            回执 {{ trace.final_receiver.receipt?.no ?? '—' }} ·
            核验 {{ trace.final_receiver.verification?.no ?? '无' }}
            （{{ trace.final_receiver.verification?.conclusion ?? '未结论' }}）
          </span>
        </template>
        <span v-else class="muted">该个体名下样本尚无检测组确认接收。</span>
      </div>
    </div>

    <div v-if="loadingBoard" class="loading-line">正在读取放归核验状态…</div>
    <template v-else-if="board.length">
      <div class="rrp-select-row">
        <label>
          <span>选择待放归救护个体</span>
          <select v-model.number="selectedId" data-testid="rescue-release-select">
            <option v-for="row in board" :key="row.rescue_id" :value="row.rescue_id">
              #{{ row.rescue_id }} {{ row.救护对象 }}（{{ row.status }} / 康复：{{ row.康复状态 }}）
            </option>
          </select>
        </label>
        <span v-if="selectedRow" class="rrp-gate-pill" :class="selectedRow.can_release ? 'open' : 'blocked'"
              data-testid="rescue-gate-pill">
          {{ selectedRow.can_release ? '核验齐备·可放归' : '放归拦截中' }}
        </span>
      </div>

      <article v-if="selectedRow" class="rrp-gate-card" :data-testid="`rescue-gate-card-${selectedRow.rescue_id}`">
        <div v-for="t in selectedRow.targets" :key="t.sample_code" class="rrp-target" :data-testid="`rescue-target-${t.sample_code}`">
          <header class="rrp-target-head">
            <strong>核验样本 {{ t.sample_code }}</strong>
            <span class="muted">{{ t.individual }} · {{ t.purpose }}</span>
            <span class="state-badge" :data-state="t.state">{{ t.state }}</span>
          </header>
          <ul class="rrp-checklist">
            <li :class="t.owner_group ? 'ok' : 'bad'" data-testid="check-received">
              <span class="ck-icon">{{ t.owner_group ? '✓' : '✕' }}</span>
              <div>
                <b>检测组真实接收（唯一检测归属）</b>
                <div v-if="t.owner_group">
                  {{ t.owner_name }}（{{ t.owner_bench }}）· 归属回执
                  <span data-testid="rescue-owner-receipt">{{ t.receipt?.no ?? '—' }}</span>
                  · 接收时间 {{ t.receipt?.received_at ?? '—' }} · 接收人 {{ t.receipt?.receiver ?? '—' }}
                </div>
                <div v-else>尚无任何检测组确认接收该样本</div>
              </div>
            </li>
            <li :class="t.result ? 'ok' : 'bad'" data-testid="check-result">
              <span class="ck-icon">{{ t.result ? '✓' : '✕' }}</span>
              <div>
                <b>本次核验检测结果</b>
                <div v-if="t.result">
                  {{ t.result.no }} · {{ t.result.group_name }} · 结论「{{ t.result.conclusion }}」<br />
                  <span class="muted">{{ t.result.method }}</span>
                </div>
                <div v-else>接收组尚未用该样本提交检测结果</div>
              </div>
            </li>
            <li :class="t.identity_confirmed ? 'ok' : 'bad'" data-testid="check-identity">
              <span class="ck-icon">{{ t.identity_confirmed ? '✓' : '✕' }}</span>
              <div>
                <b>样本台确认样本属于当前个体</b>
                <div v-if="t.identity_confirmed">已确认（{{ t.sample_code }} ↔ {{ t.individual }}）</div>
                <div v-else>样本台尚未做样本-个体同一性确认</div>
              </div>
            </li>
            <li :class="t.verification?.conclusion === '合格' ? 'ok' : 'bad'" data-testid="check-verdict">
              <span class="ck-icon">{{ t.verification?.conclusion === '合格' ? '✓' : '✕' }}</span>
              <div>
                <b>样本台交回本次合格核验</b>
                <div v-if="t.verification">
                  {{ t.verification.no }} · 结论「{{ t.verification.conclusion }}」· 核验组归属：{{ t.verification.group_name }}<br />
                  <span class="muted">{{ t.verification.summary }}</span>
                </div>
                <div v-else>尚未交回核验结论；未验收的 S24 类样本或无权组确认不能代用</div>
              </div>
            </li>
          </ul>
        </div>

        <div v-if="!selectedRow.can_release && selectedRow.reasons.length" class="rrp-reasons" data-testid="rescue-block-reasons">
          <b>拦截原因：</b>
          <ul><li v-for="(r, i) in selectedRow.reasons" :key="i">{{ r }}</li></ul>
        </div>

        <div class="rrp-actions">
          <button
            class="btn primary rrp-release-btn"
            type="button"
            data-testid="rescue-release-confirm"
            :disabled="busy || !selectedRow.can_release || !selectedRow.rehab_ready"
            @click="confirmRelease"
          >
            {{ busy ? '正在确认放归…' : '值班医生确认放归' }}
          </button>
          <span v-if="!selectedRow.rehab_ready" class="rrp-hint">康复状态须为「完全康复」后才能放归</span>
          <span v-else-if="!selectedRow.can_release" class="rrp-hint">
            请先在「样本检测转交」完成真实接收、检测结果与样本台合格核验
          </span>
        </div>

        <div v-if="receipt" class="rrp-receipt" data-testid="rescue-release-receipt">
          <h4>放归回执 · 本次实际采用的检测归属</h4>
          <dl class="rrp-receipt-grid">
            <dt>回执编号</dt><dd>{{ receipt.回执编号 }}</dd>
            <dt>救护个体</dt><dd>{{ receipt.救护对象 }} · 值班医生 {{ receipt.值班医生 }} · {{ receipt.放归时间 }}</dd>
            <dt>本次核验样本</dt><dd>{{ receipt.本次核验样本 }}（{{ receipt.样本归属救护个体 }}）</dd>
            <dt>实际检测归属</dt>
            <dd><b data-testid="rescue-receipt-group">{{ receipt.实际检测归属组 }}</b>（{{ receipt.实际检测台 }}）· 归属回执 {{ receipt.检测归属回执号 }}</dd>
            <dt>检测与核验</dt><dd>{{ receipt.检测结果编号 }}（{{ receipt.检测结论 }}）；{{ receipt.核验单编号 }}（{{ receipt.核验结论 }}）</dd>
            <dt>箱签收留存</dt><dd>{{ receipt.箱签收留存 }}</dd>
          </dl>
        </div>
      </article>
    </template>

    <div v-else class="rrp-empty">
      当前没有挂接样本检测转交记录的救护个体。可在「样本检测转交」页查看 S23（丹顶鹤#ZL023）等场景样本。
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'

import { runAction as runModuleAction } from '@/api/backend-service'
import { transferApi, type IndividualTrace, type ReleaseBoardRow, type ReleaseReceipt } from '@/api/transfer'

defineProps<{ currentRole?: string }>()

const board = ref<ReleaseBoardRow[]>([])
const loadingBoard = ref(false)
const errorMsg = ref('')
const selectedId = ref<number | null>(7)
const busy = ref(false)
const receipt = ref<ReleaseReceipt | null>(null)
const traceIndividual = ref('丹顶鹤#ZL023')
const trace = ref<IndividualTrace | null>(null)

const selectedRow = computed(() => board.value.find((r) => r.rescue_id === selectedId.value) ?? board.value[0] ?? null)

async function loadBoard(selectId?: number) {
  loadingBoard.value = true
  errorMsg.value = ''
  try {
    const res = await transferApi.releaseBoard()
    board.value = res.items
    if (selectId != null) selectedId.value = selectId
    if (selectedId.value == null && board.value.length) selectedId.value = board.value[0].rescue_id
    const current = board.value.find((r) => r.rescue_id === selectedId.value)
    if (current?.release_receipt) receipt.value = current.release_receipt as ReleaseReceipt
  } catch (error) {
    errorMsg.value = error instanceof Error ? error.message : '放归核验状态读取失败'
  } finally {
    loadingBoard.value = false
  }
}

async function loadTrace() {
  try {
    trace.value = await transferApi.trace(traceIndividual.value)
  } catch (error) {
    errorMsg.value = error instanceof Error ? error.message : '个体追溯失败'
  }
}

async function confirmRelease() {
  const row = selectedRow.value
  if (!row) return
  busy.value = true
  errorMsg.value = ''
  try {
    const result = (await runModuleAction('rescue_record', row.rescue_id, '确认放归')) as {
      ok: boolean
      message: string
      entry?: { 放归回执?: ReleaseReceipt; status?: string }
    }
    if (!result.ok) {
      errorMsg.value = result.message
      return
    }
    if (result.entry?.放归回执) receipt.value = result.entry.放归回执
    await loadBoard(row.rescue_id)
    window.dispatchEvent(new CustomEvent('rescue-data-changed'))
  } catch (error) {
    errorMsg.value = error instanceof Error ? error.message : '放归确认失败'
  } finally {
    busy.value = false
  }
}

function onDataChanged() {
  void loadBoard()
}

onMounted(() => {
  void loadBoard()
  void loadTrace()
  window.addEventListener('rescue-data-changed', onDataChanged)
})

onUnmounted(() => {
  window.removeEventListener('rescue-data-changed', onDataChanged)
})
</script>

<style scoped>
.rescue-release-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-left: 5px solid #175849;
  border-radius: 12px;
  padding: 18px 20px;
  margin: 16px 0 22px;
}
.rrp-head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; flex-wrap: wrap; }
.rrp-head h3 { margin: 0 0 6px; font-size: 19px; color: #173c32; }
.rrp-desc { margin: 0; font-size: 12.5px; color: var(--muted); line-height: 1.7; max-width: 760px; }
.rrp-link { text-decoration: none; white-space: nowrap; }
.rrp-trace {
  display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end;
  background: #f6f8f6; border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; margin: 14px 0;
}
.rrp-trace label { flex: 1 1 260px; }
.rrp-trace label span { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; }
.rrp-trace input { width: 100%; border: 1px solid #9eafa4; border-radius: 6px; padding: 8px 10px; font: inherit; }
.rrp-trace-result { flex-basis: 100%; font-size: 13px; line-height: 1.8; }
.rrp-trace-label { color: var(--muted); }
.rrp-trace-meta { color: #50665e; margin-left: 6px; }
.muted { color: #94a3b8; font-size: 12.5px; }
.loading-line { color: var(--muted); font-size: 13px; padding: 8px 0; }
.rrp-select-row { display: flex; gap: 14px; align-items: flex-end; flex-wrap: wrap; margin-bottom: 12px; }
.rrp-select-row label { flex: 1 1 320px; }
.rrp-select-row label span { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; }
.rrp-select-row select { width: 100%; border: 1px solid #9eafa4; border-radius: 6px; padding: 9px 10px; font: inherit; background: #fff; }
.rrp-gate-pill { padding: 6px 14px; border-radius: 14px; font-size: 13px; font-weight: 700; }
.rrp-gate-pill.open { background: #dcfce7; color: #166534; }
.rrp-gate-pill.blocked { background: #fee2e2; color: #991b1b; }
.rrp-gate-card { border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; background: #fcfdfc; }
.rrp-target { border-bottom: 1px dashed #dfe7e1; padding: 10px 0; }
.rrp-target:last-of-type { border-bottom: none; }
.rrp-target-head { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
.rrp-target-head strong { font-size: 15px; color: #173c32; }
.state-badge { display: inline-block; padding: 2px 9px; border-radius: 10px; font-size: 12px; font-weight: 600; background: #e6ede7; color: #344e40; }
.state-badge[data-state='已接收'] { background: #dcfce7; color: #166534; }
.state-badge[data-state='封签待核'], .state-badge[data-state='补证待复核'] { background: #fef3c7; color: #92400e; }
.state-badge[data-state='交件待确认'], .state-badge[data-state='领取冲突'] { background: #fef3c7; color: #92400e; }
.state-badge[data-state='领取冲突'] { background: #fee2e2; color: #991b1b; }
.state-badge[data-state='已交还待转交'] { background: #e0e7ff; color: #3730a3; }
.rrp-checklist { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 8px 18px; }
.rrp-checklist li { display: flex; gap: 10px; font-size: 12.5px; line-height: 1.65; }
.ck-icon {
  flex: 0 0 22px; height: 22px; width: 22px; border-radius: 50%; display: inline-grid; place-items: center;
  font-weight: 700; font-size: 13px; margin-top: 2px;
}
.rrp-checklist li.ok .ck-icon { background: #dcfce7; color: #166534; }
.rrp-checklist li.bad .ck-icon { background: #fee2e2; color: #991b1b; }
.rrp-checklist li.ok b { color: #166534; }
.rrp-checklist li.bad b { color: #991b1b; }
.rrp-reasons { background: #fdecec; border: 1px solid #f0b4b4; border-radius: 8px; padding: 10px 14px; margin: 12px 0; font-size: 12.5px; color: #991b1b; }
.rrp-reasons ul { margin: 6px 0 0; padding-left: 18px; line-height: 1.7; }
.rrp-actions { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-top: 12px; }
.rrp-release-btn { min-width: 200px; }
.rrp-hint { font-size: 12px; color: #92400e; }
.rrp-receipt { margin-top: 16px; background: #f3f9f0; border: 1px solid #9bd3b0; border-radius: 10px; padding: 14px 16px; }
.rrp-receipt h4 { margin: 0 0 10px; color: #14532d; }
.rrp-receipt-grid { display: grid; grid-template-columns: 130px 1fr; gap: 7px 14px; margin: 0; font-size: 12.5px; }
.rrp-receipt-grid dt { color: var(--muted); }
.rrp-receipt-grid dd { margin: 0; line-height: 1.7; }
.rrp-empty { background: #fff; border: 1px dashed var(--border); border-radius: 10px; padding: 22px; color: var(--muted); font-size: 13px; }
@media (max-width: 720px) {
  .rrp-receipt-grid { grid-template-columns: 1fr; }
}
</style>

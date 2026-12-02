<template>
  <section class="transfer-page" data-testid="transfer-page">
    <header class="page-head">
      <div>
        <h2>样本检测转交</h2>
        <p class="page-desc">
          已签收冷藏箱与箱内待验样本分别交接：箱级签收只追加留痕，样本支经交件处交件、检测台确认后形成唯一「检测归属回执」；
          每支样本仅允许一个检测组确认接收，缺封签样本保留待核并补证，放归核验只认真实接收组留下的本次合格结果。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="transfer-reset" type="button" :disabled="!!busy" @click="resetScenario">
          重置演示场景
        </button>
        <RouterLink class="btn primary transfer-link-btn" to="/rescue_record" data-testid="goto-rescue-workbench">
          救护工作台 · 放归闸门
        </RouterLink>
      </div>
    </header>

    <div v-if="notice" class="notice" :class="notice.kind" data-testid="transfer-notice" role="status">
      <span>{{ notice.text }}</span>
      <button class="link" type="button" @click="notice = null">关闭</button>
    </div>
    <p v-if="loadError" class="error-text" data-testid="transfer-load-error">{{ loadError }}</p>
    <p v-if="loading && !state" class="loading-line">正在加载转交场景…</p>

    <template v-if="state">
    <div class="stat-row transfer-stats">
      <article class="stat-card"><span class="stat-label">冷藏箱</span><strong class="stat-value">{{ state.boxes.length }}</strong></article>
      <article class="stat-card"><span class="stat-label">样本支</span><strong class="stat-value">{{ state.samples.length }}</strong></article>
      <article class="stat-card"><span class="stat-label">待裁决冲突</span><strong class="stat-value conflict-num">{{ openConflicts.length }}</strong></article>
      <article class="stat-card"><span class="stat-label">检测归属回执</span><strong class="stat-value">{{ state.receipts.length }}</strong></article>
      <article class="stat-card"><span class="stat-label">封签待核/补证</span><strong class="stat-value warn-num">{{ sealPendingCount }}</strong></article>
      <article class="stat-card"><span class="stat-label">合格核验</span><strong class="stat-value ok-num">{{ passedVerdicts }}</strong></article>
    </div>

    <nav class="tab-bar" data-testid="transfer-tabs">
      <button
        v-for="t in tabs"
        :key="t.key"
        type="button"
        class="tab"
        :class="{ active: tab === t.key }"
        :data-testid="`tab-${t.key}`"
        @click="switchTab(t.key)"
      >
        {{ t.label }}
        <span v-if="tabBadge(t.key)" class="tab-badge">{{ tabBadge(t.key) }}</span>
      </button>
    </nav>

    <!-- ─────────────────────── 交接页 ─────────────────────── -->
    <div v-if="tab === 'handover'" class="tab-pane" data-testid="pane-handover">
      <section v-if="openConflicts.length" class="conflict-panel" data-testid="conflict-panel">
        <h3>交接冲突待裁决（{{ openConflicts.length }}）</h3>
        <article v-for="c in openConflicts" :key="c.id" class="conflict-card" :data-testid="`conflict-${c.sample_code}`">
          <div class="conflict-title">
            <span class="conflict-id">{{ c.id }}</span>
            样本 {{ c.sample_code }} · {{ c.type }}
          </div>
          <p class="conflict-desc">{{ c.description }}</p>
          <div class="conflict-actions">
            <button class="btn primary" type="button" :data-testid="`goto-bench-a-${c.sample_code}`" @click="tab = 'benchA'">
              到{{ groupName(c.active_handover_to_group) }}检测台裁决
            </button>
            <button class="btn" type="button" @click="openDetail(sampleByCode(c.sample_code))">查看样本流转</button>
          </div>
        </article>
      </section>

      <section class="box-grid" data-testid="box-grid">
        <article v-for="b in state.boxes" :key="b.id" class="box-card" :data-testid="`box-${b.code}`">
          <header class="box-head">
            <div>
              <strong class="box-code">{{ b.code }}</strong>
              <span class="box-name">{{ b.name }}</span>
            </div>
            <span class="badge badge-green" :data-testid="`box-signed-${b.code}`">{{ groupName(b.signed_by_group) }}已签收</span>
          </header>
          <dl class="box-meta">
            <dt>箱签收链路</dt>
            <dd>运输员 {{ b.transporter }} → <b>{{ groupName(b.signed_by_group) }} {{ b.signed_by_person }}</b>，{{ b.signed_at }}</dd>
            <dt>封签 / 温度</dt>
            <dd>{{ b.box_seal_no }} · {{ b.temperature }}</dd>
            <dt>箱内样本支</dt>
            <dd>{{ b.sample_codes.join('、') }}</dd>
          </dl>
          <ol class="chain-mini">
            <li v-for="e in b.chain" :key="e.at + e.type">
              <span class="chain-time">{{ e.at.slice(5, 16) }}</span>
              <b class="chain-type">{{ e.type }}</b>
              <span class="chain-actor">{{ e.actor }}</span>
              <span class="chain-text">{{ e.text }}</span>
            </li>
          </ol>
          <p class="box-note">{{ b.note }}</p>
        </article>
      </section>

      <div class="table-scroll">
        <table class="data-table transfer-table">
          <thead>
            <tr>
              <th>样本号</th>
              <th>归属救护个体</th>
              <th>冷藏箱</th>
              <th>封签</th>
              <th>转交状态</th>
              <th>检测归属</th>
              <th>交接操作</th>
              <th>核实</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="s in state.samples"
              :key="s.code"
              :data-testid="`transfer-row-${s.code}`"
              :class="{ 'row-conflict': s.state === '领取冲突', 'row-seal': s.seal_status !== '完整' }"
            >
              <td>
                <strong>{{ s.code }}</strong>
                <div class="sub">{{ s.sample_type }} · {{ s.tube_no }}</div>
              </td>
              <td>
                <span :data-testid="`individual-${s.code}`">{{ s.individual }}</span>
                <div class="sub">{{ s.purpose }}</div>
              </td>
              <td>{{ s.box_code }}</td>
              <td>
                <span class="seal-badge" :class="sealClass(s)" :data-testid="`seal-${s.code}`">{{ s.seal_status }}</span>
                <div class="sub">{{ s.seal_no || '封签编号缺失' }}</div>
              </td>
              <td>
                <span class="state-badge" :data-state="s.state" :data-testid="`state-${s.code}`">{{ s.state }}</span>
                <div class="sub state-note">{{ s.state_note }}</div>
              </td>
              <td>
                <span v-if="s.owner_group" class="owner-tag" :data-testid="`owner-${s.code}`">
                  {{ groupName(s.owner_group) }}
                  <div class="sub">{{ receiptNo(s) }}</div>
                </span>
                <span v-else class="muted">未确认接收</span>
              </td>
              <td class="row-actions">
                <button
                  v-if="canClaimFromHandover(s, 'B')"
                  type="button"
                  class="link action-primary-link"
                  :data-testid="`btn-claim-${s.code}-B`"
                  :disabled="busy === `claim-${s.code}-B`"
                  @click="claim(s, 'B')"
                >
                  {{ claimLabel(s, 'B') }}
                </button>
                <button
                  v-if="canClaimFromHandover(s, 'A')"
                  type="button"
                  class="link"
                  :data-testid="`btn-claim-${s.code}-A`"
                  :disabled="busy === `claim-${s.code}-A`"
                  @click="claim(s, 'A')"
                >
                  {{ claimLabel(s, 'A') }}
                </button>
                <button
                  v-if="s.state === '交件待确认'"
                  type="button"
                  class="link"
                  :data-testid="`goto-bench-${activeHo(s)?.to_group}-${s.code}`"
                  @click="tab = activeHo(s)?.to_group === 'B' ? 'benchB' : 'benchA'"
                >
                  {{ groupName(activeHo(s)?.to_group) }}检测台收件裁决
                </button>
                <button
                  v-if="isSealPending(s)"
                  type="button"
                  class="link action-warn"
                  :data-testid="`btn-seal-supplement-${s.code}`"
                  @click="openSeal(s)"
                >
                  登记封签补证
                </button>
                <span v-if="!handoverActions(s).length" class="muted">—</span>
              </td>
              <td>
                <button type="button" class="link" :data-testid="`btn-detail-${s.code}`" @click="openDetail(s)">
                  流转记录 / 回执
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ─────────────────────── 甲组检测台 ─────────────────────── -->
    <div v-else-if="tab === 'benchA'" class="tab-pane bench-pane" data-testid="pane-benchA">
      <h3>甲组检测台（{{ groupMeta('A').bench }}）收件与检测</h3>
      <div v-for="ho in pendingHandovers('A')" :key="ho.id" class="handover-card" :data-testid="`ho-card-${ho.id}`">
        <div class="ho-head">
          <strong>交件单 {{ ho.id }}</strong>
          <span class="state-badge" data-state="交件待确认">{{ ho.status }}</span>
        </div>
        <p class="ho-line">样本 <b>{{ ho.signed_sample_no }}</b>（{{ ho.individual }}）由{{ ho.from_point }} {{ ho.from_clerk }} 于 {{ ho.signed_at }} 当面交至本台；{{ ho.status_note }}。</p>
        <p class="ho-route">链路：{{ ho.route_note }}</p>
        <div class="conflict-actions">
          <button
            type="button"
            class="btn primary"
            :data-testid="`btn-confirm-${ho.id}`"
            :disabled="busy === `confirm-${ho.id}`"
            @click="confirmHandover(ho)"
          >
            检测台确认收件（传回收件确认，出具归属回执）
          </button>
          <button
            type="button"
            class="btn warn-btn"
            :data-testid="`btn-return-${ho.id}`"
            @click="openReturn(ho)"
          >
            确认未收件并实际交还
          </button>
        </div>
      </div>
      <div v-if="!pendingHandovers('A').length" class="empty-state panel-empty">
        甲组检测台当前没有待传回收件确认的交件单。
      </div>

      <h4 class="pane-subtitle">甲组已确认接收、可提交检测的样本</h4>
      <SampleResultTable :samples="ownedSamples('A')" :busy="busy" @submit-result="openResult" @detail="openDetail" />
    </div>

    <!-- ─────────────────────── 乙组检测台 ─────────────────────── -->
    <div v-else-if="tab === 'benchB'" class="tab-pane bench-pane" data-testid="pane-benchB">
      <h3>乙组检测台（{{ groupMeta('B').bench }}）领取与检测</h3>

      <section v-if="bConflictClaims.length" class="conflict-panel">
        <h4>乙组发起、待裁决的领取申请</h4>
        <article v-for="c in bConflictClaims" :key="c.id" class="conflict-card" :data-testid="`b-claim-${c.sample_code}`">
          <div class="conflict-title">{{ c.id }} · 样本 {{ c.sample_code }} · {{ c.at }}</div>
          <p class="conflict-desc">领取状态：{{ c.status }}。需等待原交件检测台确认收件或实际交还；交还后可在交接页「沿原转交领取」。</p>
          <button type="button" class="btn" @click="openDetail(sampleByCode(c.sample_code))">查看冲突与流转</button>
        </article>
      </section>

      <section class="dup-panel" data-testid="duplicate-check-panel">
        <header class="dup-head">
          <h4>乙接下一箱 · 跨箱重复索取核对</h4>
          <button type="button" class="btn" data-testid="dup-refresh" :disabled="busy === 'dup'" @click="loadDupCheck(true)">
            重新核对全部箱单
          </button>
        </header>
        <p class="dup-desc">逐支核对乙组拟领取的样本：凡已被其他检测组确认接收的支一律列为重复索取并禁止领取；封签异常或他组未闭合交件也会标注。</p>
        <div v-if="dupCheck?.duplicates?.length" class="dup-alert" data-testid="dup-alert">
          <b>发现 {{ dupCheck.duplicates.length }} 支已被其他检测组接收，不得重复索取：</b>
          <span v-for="d in dupCheck.duplicates" :key="d.code" class="dup-dup-item" :data-testid="`dup-duplicate-${d.code}`">
            {{ d.code }}（{{ d.owner_name }}，{{ d.box_id }}）
          </span>
        </div>
        <div class="table-scroll">
          <table class="data-table">
            <thead><tr><th>样本</th><th>所在箱</th><th>归属个体</th><th>当前归属</th><th>乙是否可领</th><th>核对说明</th></tr></thead>
            <tbody>
              <tr v-for="item in dupCheck?.items ?? []" :key="item.code" :data-testid="`dup-row-${item.code}`">
                <td><strong>{{ item.code }}</strong></td>
                <td>{{ item.box_id }}</td>
                <td>{{ sampleByCode(item.code)?.individual }}</td>
                <td>{{ item.owner_group ? groupName(item.owner_group) : '—' }}</td>
                <td>
                  <span class="seal-badge" :class="item.claimable ? 'seal-ok' : 'seal-missing'" :data-testid="`dup-claimable-${item.code}`">
                    {{ item.claimable ? '可领取' : '不可领取' }}
                  </span>
                </td>
                <td class="dup-reasons">{{ item.reasons.join('；') || '无冲突' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <h4 class="pane-subtitle">交接页仍可领取的样本（封签完整、无未闭合交件）</h4>
      <div class="table-scroll">
        <table class="data-table">
          <thead><tr><th>样本号</th><th>归属个体</th><th>冷藏箱</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="code in state.eligibility.B.claimable" :key="code" :data-testid="`b-claimable-row-${code}`">
              <td><strong>{{ code }}</strong></td>
              <td>{{ sampleByCode(code)?.individual }}</td>
              <td>{{ sampleByCode(code)?.box_code }}</td>
              <td><span class="state-badge" :data-state="sampleByCode(code)?.state">{{ sampleByCode(code)?.state }}</span></td>
              <td class="row-actions">
                <button type="button" class="link action-primary-link" :data-testid="`btn-b-receive-${code}`"
                        :disabled="busy === `claim-${code}-B`" @click="claim(sampleByCode(code)!, 'B')">
                  乙组接收（沿交接页领取）
                </button>
              </td>
            </tr>
            <tr v-if="!state.eligibility.B.claimable.length"><td colspan="5" class="empty-state">暂无可领取样本</td></tr>
          </tbody>
        </table>
      </div>

      <h4 class="pane-subtitle">乙组已确认接收、可提交检测的样本</h4>
      <SampleResultTable :samples="ownedSamples('B')" :busy="busy" @submit-result="openResult" @detail="openDetail" />
    </div>

    <!-- ─────────────────────── 样本台 ─────────────────────── -->
    <div v-else-if="tab === 'bench'" class="tab-pane" data-testid="pane-sample-bench">
      <h3>样本台：封签复核、样本-个体同一性确认与合格核验交回</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>样本</th><th>随样归属救护个体</th><th>封签</th><th>检测归属</th><th>身份确认</th><th>核验结论</th><th>样本台操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="s in state.samples" :key="s.code" :data-testid="`bench-row-${s.code}`">
              <td><strong>{{ s.code }}</strong><div class="sub">{{ s.box_code }}</div></td>
              <td>{{ s.individual }}</td>
              <td>
                <span class="seal-badge" :class="sealClass(s)">{{ s.seal_status }}</span>
                <div class="sub">{{ s.seal_no || '缺失' }}</div>
                <div v-if="s.supplements.length" class="sub">补证 {{ s.supplements.length }} 次</div>
              </td>
              <td><span v-if="s.owner_group">{{ groupName(s.owner_group) }}<div class="sub">{{ receiptNo(s) }}</div></span><span v-else class="muted">未接收</span></td>
              <td>
                <span v-if="s.identity_confirmed" class="ok-text">已确认 {{ s.identity_confirmed_at?.slice(5, 16) }}</span>
                <span v-else class="muted">未确认</span>
              </td>
              <td>
                <span v-if="s.verifications.length" :class="s.verifications[s.verifications.length - 1].conclusion === '合格' ? 'ok-text' : 'warn-text'">
                  {{ s.verifications[s.verifications.length - 1].no }} · {{ s.verifications[s.verifications.length - 1].conclusion }}
                </span>
                <span v-else class="muted">未交回</span>
              </td>
              <td class="row-actions bench-actions">
                <button v-if="s.seal_status !== '完整'" type="button" class="link action-warn"
                        :data-testid="`bench-seal-supplement-${s.code}`" @click="openSeal(s)">登记补证</button>
                <template v-if="s.seal_status === '补证待核'">
                  <button type="button" class="link ok-text" :data-testid="`bench-seal-pass-${s.code}`"
                          :disabled="busy === `seal-recheck-${s.code}`" @click="recheckSeal(s, true)">封签复核通过</button>
                  <button type="button" class="link action-warn" :data-testid="`bench-seal-fail-${s.code}`"
                          @click="recheckSeal(s, false)">复核不通过</button>
                </template>
                <button v-if="s.owner_group && !s.identity_confirmed" type="button" class="link"
                        :data-testid="`bench-identity-${s.code}`" :disabled="busy === `identity-${s.code}`"
                        @click="confirmIdentity(s)">确认属于当前个体</button>
                <button v-if="s.identity_confirmed" type="button" class="link action-primary-link"
                        :data-testid="`bench-verdict-${s.code}`" @click="openVerdict(s)">
                  {{ s.verifications.length ? '重新交回核验结论' : '交回合格核验' }}
                </button>
                <button type="button" class="link" :data-testid="`bench-detail-${s.code}`" @click="openDetail(s)">
                  交件/流转记录
                </button>
                <span v-if="!s.owner_group" class="muted">样本未被检测组接收，不能核验</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="bench-hint">
        规程提示：S24 类缺封签样本先保留待核并继续补证；封签补核通过前任何检测组都不能领取，
        样本台也不能向实验室声称已验收到。核验结论只对随样携带的救护个体与本次用途负责。
      </p>
    </div>

    <!-- ─────────────────────── 个体追溯 / 放归闸门 ─────────────────────── -->
    <div v-else-if="tab === 'trace'" class="tab-pane" data-testid="pane-trace">
      <section class="trace-search">
        <label>
          <span>按具体救护个体查询试样最终由谁接收</span>
          <input v-model="traceIndividual" data-testid="trace-individual-input" placeholder="例如 丹顶鹤#ZL023"
                 @keyup.enter="loadTrace" />
        </label>
        <button class="btn primary" type="button" data-testid="trace-search-btn" :disabled="traceLoading" @click="loadTrace">查询追溯</button>
        <button v-for="q in ['丹顶鹤#ZL023', '丹顶鹤#ZL024']" :key="q" type="button" class="btn ghost chip" @click="traceIndividual = q; loadTrace()">
          {{ q }}
        </button>
      </section>

      <div v-if="trace" class="trace-result" data-testid="trace-result">
        <div v-if="trace.final_receiver" class="receiver-card" data-testid="trace-final-receiver">
          <span class="receiver-label">试样最终接收方</span>
          <strong class="receiver-group">{{ trace.final_receiver.owner_name }}（{{ trace.final_receiver.owner_bench }}）</strong>
          <span>样本 {{ trace.final_receiver.sample_code }} · 归属个体 {{ trace.final_receiver.individual }}</span>
          <span v-if="trace.final_receiver.receipt">检测归属回执 {{ trace.final_receiver.receipt.no }} · {{ trace.final_receiver.receipt.received_at }}</span>
          <span v-if="trace.final_receiver.verification">核验 {{ trace.final_receiver.verification.no }}：{{ trace.final_receiver.verification.conclusion }}</span>
        </div>
        <div v-else class="empty-state panel-empty">该个体名下样本尚无检测组确认接收。</div>

        <article v-for="s in trace.samples" :key="s.code" class="trace-sample-card" :data-testid="`trace-sample-${s.code}`">
          <header>
            <strong>{{ s.code }}</strong>
            <span class="state-badge" :data-state="s.state">{{ s.state }}</span>
            <span v-if="s.owner_group" class="owner-tag">{{ groupName(s.owner_group) }} · {{ receiptNo(s) }}</span>
          </header>
          <ul class="trace-chain">
            <li v-for="e in s.chain" :key="e.at + e.type">
              <span class="chain-time">{{ e.at }}</span><b>{{ e.type }}</b> {{ e.actor }} — {{ e.text }}
            </li>
          </ul>
        </article>
      </div>

      <h3 class="pane-subtitle">救护工作台放归核验闸门（值班医生视角）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead><tr><th>救护个体</th><th>救护状态</th><th>核验样本</th><th>真实接收组</th><th>检测结果</th><th>合格核验</th><th>闸门</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="row in board" :key="row.rescue_id" :data-testid="`release-board-row-${row.rescue_id}`">
              <td><strong>{{ row.救护对象 }}</strong><div class="sub">救护记录 #{{ row.rescue_id }} · {{ row.救护人 }}</div></td>
              <td>{{ row.status }}<div class="sub">康复：{{ row.康复状态 }}</div></td>
              <td>
                <template v-for="t in row.targets" :key="t.sample_code">
                  <div class="target-line" :class="{ satisfied: t.satisfied }">{{ t.sample_code }}（{{ t.purpose }}）</div>
                </template>
              </td>
              <td>
                <template v-for="t in row.targets" :key="'o' + t.sample_code">
                  <div :data-testid="`gate-owner-${row.rescue_id}-${t.sample_code}`">
                    {{ t.owner_name || '未接收' }}<div class="sub">{{ t.receipt?.no || '无归属回执' }}</div>
                  </div>
                </template>
              </td>
              <td>
                <template v-for="t in row.targets" :key="'r' + t.sample_code">
                  <div>{{ t.result ? `${t.result.no} · ${t.result.conclusion}` : '未留下结果' }}</div>
                </template>
              </td>
              <td>
                <template v-for="t in row.targets" :key="'v' + t.sample_code">
                  <div :class="t.verification?.conclusion === '合格' ? 'ok-text' : 'warn-text'">
                    {{ t.verification ? `${t.verification.no} · ${t.verification.conclusion}` : '未交回' }}
                  </div>
                </template>
              </td>
              <td>
                <span v-if="row.can_release" class="badge badge-green" data-testid="gate-open">放行就绪</span>
                <span v-else class="badge badge-red" :title="row.reasons.join('；')" data-testid="gate-blocked">拦截中</span>
                <ul v-if="!row.can_release" class="gate-reasons">
                  <li v-for="(reason, i) in row.reasons" :key="i">{{ reason }}</li>
                </ul>
              </td>
              <td class="row-actions">
                <button
                  type="button"
                  class="btn primary"
                  :data-testid="`btn-confirm-release-${row.rescue_id}`"
                  :disabled="busy === `release-${row.rescue_id}` || !row.can_release || !row.rehab_ready"
                  :title="!row.rehab_ready ? '康复状态未达到完全康复，不能放归' : ''"
                  @click="confirmRelease(row)"
                >
                  值班医生确认放归
                </button>
                <RouterLink class="link" :to="`/rescue_record`">去救护工作台</RouterLink>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="latestReleaseReceipt" class="receipt-card" data-testid="release-receipt-card">
        <h4>放归回执（本次实际采用的检测归属）</h4>
        <dl class="receipt-grid">
          <dt>回执编号</dt><dd>{{ latestReleaseReceipt.回执编号 }}</dd>
          <dt>救护个体</dt><dd>{{ latestReleaseReceipt.救护对象 }}（{{ latestReleaseReceipt.值班医生 }}，{{ latestReleaseReceipt.放归时间 }}）</dd>
          <dt>采用样本</dt><dd>{{ latestReleaseReceipt.本次核验样本 }} · {{ latestReleaseReceipt.样本归属救护个体 }}</dd>
          <dt>实际检测归属</dt><dd><b>{{ latestReleaseReceipt.实际检测归属组 }}</b>（{{ latestReleaseReceipt.实际检测台 }}）｜回执 {{ latestReleaseReceipt.检测归属回执号 }}</dd>
          <dt>检测/核验</dt><dd>{{ latestReleaseReceipt.检测结果编号 }}（{{ latestReleaseReceipt.检测结论 }}）｜{{ latestReleaseReceipt.核验单编号 }}（{{ latestReleaseReceipt.核验结论 }}）</dd>
          <dt>箱签收留存</dt><dd>{{ latestReleaseReceipt.箱签收留存 }}</dd>
        </dl>
      </div>
    </div>

    <!-- ─────────────────────── 回执台账 ─────────────────────── -->
    <div v-else-if="tab === 'ledger'" class="tab-pane" data-testid="pane-ledger">
      <h3>检测归属回执台账（每支样本至多一张有效接收回执）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead><tr><th>回执号</th><th>样本</th><th>归属个体</th><th>检测组/检测台</th><th>接收时间</th><th>接收人</th><th>领取方式</th><th>链路依据</th></tr></thead>
          <tbody>
            <tr v-for="r in state.receipts" :key="r.id" :data-testid="`receipt-row-${r.no}`">
              <td><strong>{{ r.no }}</strong></td>
              <td>{{ r.sample_code }}</td>
              <td>{{ r.individual }}</td>
              <td>{{ r.group_name }}<div class="sub">{{ r.bench }}</div></td>
              <td>{{ r.received_at }}</td>
              <td>{{ r.receiver }}</td>
              <td>{{ r.via }}</td>
              <td class="route-cell">{{ r.route_note }}</td>
            </tr>
            <tr v-if="!state.receipts.length"><td colspan="8" class="empty-state">尚无检测组确认接收，回执将在收件确认后生成</td></tr>
          </tbody>
        </table>
      </div>

      <h3 class="pane-subtitle">交件单台账（交件处签号 → 检测台收件/交还）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead><tr><th>交件单</th><th>样本</th><th>目标检测台</th><th>状态</th><th>交件签号时间</th><th>收件确认</th><th>交还</th></tr></thead>
          <tbody>
            <tr v-for="h in state.handovers" :key="h.id" :data-testid="`handover-row-${h.id}`">
              <td><strong>{{ h.id }}</strong></td>
              <td>{{ h.signed_sample_no }}</td>
              <td>{{ h.to_bench }}</td>
              <td><span class="state-badge" :data-state="h.status">{{ h.status }}</span></td>
              <td>{{ h.signed_at }} · {{ h.from_clerk }}</td>
              <td>{{ h.receipt_no ? `${h.receipt_no} @ ${h.receipt_at}` : '未传回' }}</td>
              <td>{{ h.returned_at ? `${h.return_person} @ ${h.returned_at}` : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3 class="pane-subtitle">冲突台账</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead><tr><th>冲突单</th><th>样本</th><th>类型</th><th>状态/裁决</th><th>时间</th></tr></thead>
          <tbody>
            <tr v-for="c in state.conflicts" :key="c.id">
              <td>{{ c.id }}</td><td>{{ c.sample_code }}</td><td>{{ c.type }}</td>
              <td>{{ c.status }}<div class="sub">{{ c.resolution || '' }}</div></td><td>{{ c.raised_at }}</td>
            </tr>
            <tr v-if="!state.conflicts.length"><td colspan="5" class="empty-state">暂无冲突</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ─────────────────────── 通用弹窗 ─────────────────────── -->
    <div v-if="modal" class="modal-backdrop" data-testid="transfer-modal-backdrop" @click.self="closeModal">
      <form class="modal transfer-modal" @submit.prevent="submitModal">
        <h3>{{ modalTitle }}</h3>

        <template v-if="modal.kind === 'detail' && detailSample">
          <div class="detail-head">
            <strong>{{ detailSample.code }}</strong>
            <span class="state-badge" :data-state="detailSample.state">{{ detailSample.state }}</span>
            <span>{{ detailSample.individual }}</span>
          </div>
          <h4>流转时间线</h4>
          <ul class="detail-chain">
            <li v-for="e in detailSample.chain" :key="e.at + e.type">
              <span class="chain-time">{{ e.at }}</span><b>{{ e.type }}</b> {{ e.actor }}<br />{{ e.text }}
            </li>
          </ul>
          <h4>交件单</h4>
          <div v-for="h in detailSample.handovers" :key="h.id" class="detail-record">
            {{ h.id }} → {{ h.to_bench }}：{{ h.status }}<span v-if="h.return_reason">；交还原因：{{ h.return_reason }}</span>
          </div>
          <h4>检测归属回执</h4>
          <div v-for="r in detailSample.receipts" :key="r.id" class="detail-record ok-text">{{ r.no }} · {{ r.group_name }} · {{ r.received_at }}</div>
          <div v-if="!detailSample.receipts.length" class="muted">尚无回执</div>
          <h4>检测结果 / 核验</h4>
          <div v-for="r in detailSample.results" :key="r.id" class="detail-record">{{ r.no }} · {{ r.group_name }} · {{ r.conclusion }}</div>
          <div v-for="v in detailSample.verifications" :key="v.id" class="detail-record">{{ v.no }} · {{ v.conclusion }} · {{ v.summary }}</div>
        </template>

        <template v-else>
          <label v-if="modal.kind === 'result'" class="create-field">
            <span>检测方法</span>
            <input v-model="form.method" data-testid="form-result-method" />
          </label>
          <label v-if="modal.kind === 'result'" class="create-field">
            <span>检测结论</span>
            <input v-model="form.conclusion" data-testid="form-result-conclusion" />
          </label>
          <label v-if="modal.kind === 'result'" class="create-field">
            <span>结果说明（将挂到本次核验用途）</span>
            <textarea v-model="form.summary" rows="3" data-testid="form-result-summary"></textarea>
          </label>
          <label v-if="modal.kind === 'result'" class="create-field">
            <span>检测人</span>
            <input v-model="form.operator" data-testid="form-result-operator" />
          </label>

          <label v-if="modal.kind === 'seal'" class="create-field">
            <span>新封签编号</span>
            <input v-model="form.sealNo" data-testid="form-seal-no" placeholder="如 FS-S24-NEW-09" />
          </label>
          <label v-if="modal.kind === 'seal'" class="create-field">
            <span>补证说明（封签照片/交接签字等证据）</span>
            <textarea v-model="form.evidence" rows="3" data-testid="form-seal-evidence"></textarea>
          </label>

          <label v-if="modal.kind === 'verdict'" class="create-field">
            <span>核验结论</span>
            <select v-model="form.conclusion" data-testid="form-verdict-conclusion">
              <option value="合格">合格（支持本次放归）</option>
              <option value="不合格">不合格（保持放归拦截）</option>
            </select>
          </label>
          <label v-if="modal.kind === 'verdict'" class="create-field">
            <span>核验说明</span>
            <textarea v-model="form.summary" rows="3" data-testid="form-verdict-summary"></textarea>
          </label>
          <label v-if="modal.kind === 'verdict'" class="create-field">
            <span>样本台核验人</span>
            <input v-model="form.operator" data-testid="form-verdict-operator" />
          </label>

          <label v-if="modal.kind === 'return'" class="create-field">
            <span>交还/未收件原因</span>
            <textarea v-model="form.reason" rows="3" data-testid="form-return-reason"></textarea>
          </label>
        </template>

        <div class="page-actions modal-actions">
          <button class="btn" type="button" @click="closeModal">取消</button>
          <button v-if="modal.kind !== 'detail'" class="btn primary" type="submit" data-testid="modal-submit" :disabled="busy === 'modal'">
            {{ busy === 'modal' ? '提交中…' : '确认提交' }}
          </button>
          <button v-else class="btn primary" type="button" @click="closeModal">关闭</button>
        </div>
      </form>
    </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue'

import { runAction as runModuleAction } from '@/api/backend-service'
import {
  transferApi,
  type ReleaseBoardRow,
  type ReleaseReceipt,
  type TransferSample,
  type TransferState,
} from '@/api/transfer'

defineProps<{ currentRole?: string }>()

type TabKey = 'handover' | 'benchA' | 'benchB' | 'bench' | 'trace' | 'ledger'
type ModalKind = 'result' | 'seal' | 'verdict' | 'return' | 'detail'

interface ModalState {
  kind: ModalKind
  code?: string
  hoId?: string
}

interface Notice {
  kind: 'ok' | 'err'
  text: string
}

const tabs: { key: TabKey; label: string }[] = [
  { key: 'handover', label: '交接页' },
  { key: 'benchA', label: '甲组检测台' },
  { key: 'benchB', label: '乙组检测台' },
  { key: 'bench', label: '样本台' },
  { key: 'trace', label: '个体追溯 / 放归' },
  { key: 'ledger', label: '回执台账' },
]

const state = ref<TransferState | null>(null)
const board = ref<ReleaseBoardRow[]>([])
const dupCheck = ref<Awaited<ReturnType<typeof transferApi.duplicateCheck>> | null>(null)
const trace = ref<Awaited<ReturnType<typeof transferApi.trace>> | null>(null)
const traceIndividual = ref('丹顶鹤#ZL023')
const traceLoading = ref(false)
const loading = ref(false)
const loadError = ref('')
const tab = ref<TabKey>('handover')
const notice = ref<Notice | null>(null)
const busy = ref('')
const modal = ref<ModalState | null>(null)
const detailSample = ref<TransferSample | null>(null)
const latestReleaseReceipt = ref<ReleaseReceipt | null>(null)

const form = ref({
  method: '遗传身份核验：mtDNA COI 测序 + 微卫星位点比对',
  conclusion: '合格：样本与来源个体遗传档案匹配',
  summary: '',
  operator: '',
  sealNo: '',
  evidence: '',
  reason: '检测台核对后确认未收件，实物当面交还样本交件处，由负责人安排其他检测组承接',
})

const groupMeta = (g: string) =>
  state.value?.groups.find((x) => x.code === g) ?? { code: g, name: g, bench: g, leader: '' }
const groupName = (g?: string | null) => (g ? groupMeta(g).name : '—')

const openConflicts = computed(() => (state.value?.conflicts ?? []).filter((c) => c.status === '待裁决'))
const sealPendingCount = computed(
  () => (state.value?.samples ?? []).filter((s) => s.seal_status !== '完整').length,
)
const passedVerdicts = computed(
  () => (state.value?.verifications ?? []).filter((v) => v.conclusion === '合格').length,
)
const bConflictClaims = computed(() =>
  (state.value?.claims ?? []).filter((c) => c.group === 'B' && c.status === '冲突待处理'),
)

function sampleByCode(code?: string): TransferSample | undefined {
  if (!code) return undefined
  return state.value?.samples.find((s) => s.code === code)
}

function activeHo(s: TransferSample | undefined) {
  if (!s?.active_handover_id) return undefined
  return state.value?.handovers.find((h) => h.id === s.active_handover_id)
}

function receiptNo(s: TransferSample): string {
  return s.receipts.find((r) => r.id === s.owner_receipt_id)?.no ?? ''
}

function isSealPending(s: TransferSample): boolean {
  return s.seal_status !== '完整'
}

function sealClass(s: TransferSample): string {
  if (s.seal_status === '完整') return 'seal-ok'
  if (s.seal_status === '补证待核') return 'seal-wait'
  return 'seal-missing'
}

function rowClass(s: TransferSample): Record<string, boolean> {
  return { 'row-conflict': s.state === '领取冲突', 'row-seal': s.seal_status !== '完整' }
}

function pendingHandovers(group: 'A' | 'B') {
  return (state.value?.handovers ?? []).filter(
    (h) => h.to_group === group && h.status === '待收件确认',
  )
}

function ownedSamples(group: 'A' | 'B'): TransferSample[] {
  return (state.value?.samples ?? []).filter((s) => s.owner_group === group)
}

function canClaimFromHandover(s: TransferSample, group: 'A' | 'B'): boolean {
  if (s.owner_group) return false
  if (s.seal_status !== '完整') return false
  const ho = activeHo(s)
  // 交件待确认给同组时，应走检测台收件确认；给他组时允许发起领取以登记冲突。
  if (ho && ho.status === '待收件确认' && ho.to_group === group) return false
  return true
}

function claimLabel(s: TransferSample, group: 'A' | 'B'): string {
  if (s.state === '已交还待转交') return `${groupName(group)}沿原转交领取`
  return group === 'B' ? '乙发起领取' : '甲组发起领取'
}

function handoverActions(s: TransferSample): string[] {
  const actions: string[] = []
  if (canClaimFromHandover(s, 'B')) actions.push('claim-B')
  if (canClaimFromHandover(s, 'A')) actions.push('claim-A')
  if (s.state === '交件待确认') actions.push('bench-decide')
  if (isSealPending(s)) actions.push('seal')
  return actions
}

function tabBadge(key: TabKey): number {
  if (key === 'handover') return openConflicts.value.length
  if (key === 'benchA') return pendingHandovers('A').length
  if (key === 'benchB') return bConflictClaims.value.length
  if (key === 'bench') return sealPendingCount.value
  return 0
}

function switchTab(key: TabKey) {
  tab.value = key
  if (key === 'trace') void loadBoard()
  if (key === 'benchB') void loadDupCheck()
}

async function reload() {
  loading.value = true
  loadError.value = ''
  try {
    state.value = await transferApi.state()
    void loadDupCheck()
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : '转交场景读取失败'
  } finally {
    loading.value = false
  }
}

async function loadDupCheck(manual = false) {
  if (manual) busy.value = 'dup'
  try {
    dupCheck.value = await transferApi.duplicateCheck('B')
  } catch (error) {
    if (manual) notice.value = { kind: 'err', text: error instanceof Error ? error.message : '重复索取核对失败' }
  } finally {
    if (manual) busy.value = ''
  }
}

async function loadTrace() {
  traceLoading.value = true
  try {
    trace.value = await transferApi.trace(traceIndividual.value)
  } catch (error) {
    notice.value = { kind: 'err', text: error instanceof Error ? error.message : '追溯查询失败' }
  } finally {
    traceLoading.value = false
  }
}

async function loadBoard() {
  try {
    const res = await transferApi.releaseBoard()
    board.value = res.items
  } catch (error) {
    notice.value = { kind: 'err', text: error instanceof Error ? error.message : '放归看板读取失败' }
  }
}

function showResult(result: { ok: boolean; message: string }, busyKey: string) {
  busy.value = ''
  if (!result.ok) {
    notice.value = { kind: 'err', text: result.message }
    return false
  }
  notice.value = { kind: 'ok', text: result.message }
  return true
}

async function resetScenario() {
  busy.value = 'reset'
  try {
    const r = await transferApi.reset()
    if (r.ok) notice.value = { kind: 'ok', text: r.message }
    await reload()
    await loadBoard()
    if (traceIndividual.value) await loadTrace()
  } catch (error) {
    notice.value = { kind: 'err', text: error instanceof Error ? error.message : '重置失败' }
  } finally {
    busy.value = ''
  }
}

async function claim(s: TransferSample, group: 'A' | 'B') {
  const key = `claim-${s.code}-${group}`
  busy.value = key
  try {
    const r = await transferApi.claim(s.code, group, groupMeta(group).leader)
    if (showResult(r, key)) {
      await reload()
      if (tab.value === 'trace') await loadBoard()
    }
  } catch (error) {
    busy.value = ''
    notice.value = { kind: 'err', text: error instanceof Error ? error.message : '领取失败' }
  }
}

async function confirmHandover(ho: NonNullable<TransferState['handovers'][number]>) {
  const key = `confirm-${ho.id}`
  busy.value = key
  try {
    const r = await transferApi.confirmHandover(ho.id, ho.to_group as 'A' | 'B', ho.to_bench === groupMeta('A').bench ? groupMeta('A').leader : groupMeta('B').leader)
    if (showResult(r, key)) await reload()
  } catch (error) {
    busy.value = ''
    notice.value = { kind: 'err', text: error instanceof Error ? error.message : '收件确认失败' }
  }
}

function openReturn(ho: TransferState['handovers'][number]) {
  modal.value = { kind: 'return', hoId: ho.id }
  form.value.reason = '检测台核对后确认未收件，实物当面交还样本交件处，由负责人安排其他检测组承接'
}

function openResult(s: TransferSample) {
  modal.value = { kind: 'result', code: s.code }
  form.value.summary = `检测结果用于 ${s.individual}「${s.purpose}」，样本编号 ${s.code}`
  form.value.operator = s.owner_group ? groupMeta(s.owner_group).leader : ''
}

function openSeal(s: TransferSample) {
  modal.value = { kind: 'seal', code: s.code }
  form.value.sealNo = ''
  form.value.evidence = '现场重新施加防伪封签、拍照留档，交件处与样本台双方签字确认'
}

function openVerdict(s: TransferSample) {
  modal.value = { kind: 'verdict', code: s.code }
  form.value.conclusion = '合格'
  form.value.summary = `样本台核对 ${s.code} 管号、封签与样本-个体归属一致；依据${s.owner_group ? groupName(s.owner_group) : ''}检测结果，交回${s.individual}放归前本次核验合格结论`
  form.value.operator = '许验'
}

function openDetail(s: TransferSample | undefined) {
  if (!s) return
  detailSample.value = s
  modal.value = { kind: 'detail', code: s.code }
}

function closeModal() {
  modal.value = null
  detailSample.value = null
  busy.value = ''
}

const modalTitle = computed(() => {
  switch (modal.value?.kind) {
    case 'result': return `提交检测结果 · ${modal.value.code ?? ''}`
    case 'seal': return `封签补证 · ${modal.value.code ?? ''}`
    case 'verdict': return `样本台交回核验结论 · ${modal.value.code ?? ''}`
    case 'return': return `检测台确认未收件并交还 · ${modal.value.hoId ?? ''}`
    case 'detail': return `样本流转与归属回执 · ${modal.value.code ?? ''}`
    default: return ''
  }
})

async function submitModal() {
  if (!modal.value) return
  busy.value = 'modal'
  const m = modal.value
  try {
    if (m.kind === 'result' && m.code) {
      const s = sampleByCode(m.code)
      const r = await transferApi.submitResult(m.code, {
        group: s?.owner_group ?? 'B',
        method: form.value.method,
        conclusion: form.value.conclusion,
        summary: form.value.summary,
        operator: form.value.operator,
        purpose: s?.purpose,
        rescue_id: s?.rescue_id ?? null,
      })
      if (!showResult(r, 'modal')) return
    } else if (m.kind === 'seal' && m.code) {
      const r = await transferApi.supplementSeal(m.code, form.value.sealNo, form.value.evidence, '许验')
      if (!showResult(r, 'modal')) return
    } else if (m.kind === 'verdict' && m.code) {
      const s = sampleByCode(m.code)
      const r = await transferApi.issueVerdict(m.code, {
        conclusion: form.value.conclusion,
        summary: form.value.summary,
        operator: form.value.operator || '许验',
        rescue_id: s?.rescue_id ?? null,
        purpose: s?.purpose,
      })
      if (!showResult(r, 'modal')) return
    } else if (m.kind === 'return' && m.hoId) {
      const ho = state.value?.handovers.find((h) => h.id === m.hoId)
      const hoGroup = (ho?.to_group ?? '') as 'A' | 'B' | ''
      const r = await transferApi.returnHandover(m.hoId, form.value.reason, groupMeta(ho?.to_group ?? 'A').leader, hoGroup)
      if (!showResult(r, 'modal')) return
    }
    closeModal()
    await reload()
    if (tab.value === 'trace') await loadBoard()
  } catch (error) {
    busy.value = ''
    notice.value = { kind: 'err', text: error instanceof Error ? error.message : '提交失败' }
  }
}

async function recheckSeal(s: TransferSample, passed: boolean) {
  const key = `seal-recheck-${s.code}`
  busy.value = key
  try {
    const r = await transferApi.recheckSeal(
      s.code, passed,
      passed ? '新封签编号与补证记录一致、外观完好' : '新封签仍无法核对，需继续补证',
      '许验',
    )
    if (showResult(r, key)) await reload()
  } catch (error) {
    busy.value = ''
    notice.value = { kind: 'err', text: error instanceof Error ? error.message : '封签复核失败' }
  }
}

async function confirmIdentity(s: TransferSample) {
  const key = `identity-${s.code}`
  busy.value = key
  try {
    const r = await transferApi.confirmIdentity(s.code, s.individual, '许验')
    if (showResult(r, key)) await reload()
  } catch (error) {
    busy.value = ''
    notice.value = { kind: 'err', text: error instanceof Error ? error.message : '身份确认失败' }
  }
}

async function confirmRelease(row: ReleaseBoardRow) {
  const key = `release-${row.rescue_id}`
  busy.value = key
  try {
    const result = await runModuleAction('rescue_record', row.rescue_id, '确认放归') as {
      ok: boolean; message: string; entry?: { 放归回执?: ReleaseReceipt }
    }
    busy.value = ''
    if (!result.ok) {
      notice.value = { kind: 'err', text: result.message }
      return
    }
    notice.value = { kind: 'ok', text: result.message }
    if (result.entry?.放归回执) latestReleaseReceipt.value = result.entry.放归回执
    await loadBoard()
    window.dispatchEvent(new CustomEvent('rescue-data-changed'))
  } catch (error) {
    busy.value = ''
    notice.value = { kind: 'err', text: error instanceof Error ? error.message : '放归确认失败' }
  }
}

onMounted(async () => {
  await reload()
  await loadBoard()
  await loadTrace()
})

// 检测台样本结果表（内联函数式组件，避免再建文件）
const SampleResultTable = {
  props: { samples: { type: Array as () => TransferSample[], default: () => [] }, busy: { type: String, default: '' } },
  emits: ['submit-result', 'detail'],
  setup(props: { samples: TransferSample[]; busy: string }, { emit }: { emit: (e: 'submit-result' | 'detail', s: TransferSample) => void }) {
    return () =>
      h('div', { class: 'table-scroll' }, [
        h('table', { class: 'data-table' }, [
          h('thead', {}, h('tr', {}, ['样本号', '归属个体', '检测结果', '核验', '操作'].map((x) => h('th', {}, x)))),
          h('tbody', {}, props.samples.length
            ? props.samples.map((s) =>
                h('tr', { key: s.code, 'data-testid': `owned-row-${s.code}` }, [
                  h('td', {}, [h('strong', s.code), h('div', { class: 'sub' }, s.sample_type)]),
                  h('td', s.individual),
                  h('td', s.results.length ? `${s.results[s.results.length - 1].no} · ${s.results[s.results.length - 1].conclusion}` : '未提交'),
                  h('td', s.verifications.length ? `${s.verifications[s.verifications.length - 1].no} · ${s.verifications[s.verifications.length - 1].conclusion}` : '未交回'),
                  h('td', { class: 'row-actions' }, [
                    h('button', {
                      type: 'button', class: 'link action-primary-link',
                      'data-testid': `btn-submit-result-${s.code}`,
                      disabled: props.busy === `modal`,
                      onClick: () => emit('submit-result', s),
                    }, s.results.length ? '补充/更新检测结果' : '提交检测结果'),
                    h('button', { type: 'button', class: 'link', 'data-testid': `btn-detail-owned-${s.code}`, onClick: () => emit('detail', s) }, '流转/回执'),
                  ]),
                ]))
            : [h('tr', {}, h('td', { colspan: 5, class: 'empty-state' }, '该检测组暂无已接收样本'))]),
        ]),
      ])
  },
}
</script>

<style scoped>
.transfer-page { min-width: 0; }
.transfer-link-btn { text-decoration: none; display: inline-flex; align-items: center; }
.notice {
  display: flex; justify-content: space-between; gap: 12px; align-items: flex-start;
  padding: 10px 14px; border-radius: 8px; margin: 10px 0; font-size: 13px; line-height: 1.6;
  border: 1px solid;
}
.notice.ok { background: #e7f6ec; border-color: #9bd3b0; color: #166534; }
.notice.err { background: #fdecec; border-color: #f0b4b4; color: #991b1b; }
.loading-line { color: var(--muted); font-size: 13px; }
.transfer-stats .stat-value { font-size: 22px; }
.conflict-num { color: #b42318; }
.warn-num { color: #b45309; }
.ok-num { color: #166534; }
.tab-bar { display: flex; flex-wrap: wrap; gap: 6px; margin: 14px 0 12px; border-bottom: 1px solid var(--border); }
.tab {
  border: 1px solid var(--border); border-bottom: none; background: #eef3ef; color: #344e40;
  padding: 9px 16px; border-radius: 10px 10px 0 0; cursor: pointer; font-size: 13px; min-height: 40px;
  display: inline-flex; align-items: center; gap: 6px;
}
.tab.active { background: #fff; font-weight: 700; color: #175849; box-shadow: 0 -2px 0 #175849 inset; }
.tab-badge { background: #b42318; color: #fff; border-radius: 10px; font-size: 11px; padding: 0 7px; line-height: 18px; }
.tab-pane { animation: fade-in 0.15s ease; }
@keyframes fade-in { from { opacity: 0.4; } to { opacity: 1; } }
.conflict-panel {
  background: #fff7ed; border: 1px solid #f0c98b; border-radius: 10px; padding: 14px 16px; margin-bottom: 14px;
}
.conflict-panel h3, .conflict-panel h4 { margin: 0 0 10px; color: #9a3412; }
.conflict-card { background: #fff; border: 1px solid #f3d9b8; border-radius: 8px; padding: 12px 14px; margin-bottom: 10px; }
.conflict-card:last-child { margin-bottom: 0; }
.conflict-title { font-weight: 700; font-size: 14px; color: #7c2d12; margin-bottom: 6px; }
.conflict-id {
  display: inline-block; background: #fee2e2; color: #991b1b; border-radius: 4px;
  padding: 1px 7px; font-size: 12px; margin-right: 8px; font-family: monospace;
}
.conflict-desc { font-size: 13px; color: #5b4636; line-height: 1.7; margin: 0 0 10px; }
.conflict-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.box-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 14px; margin-bottom: 16px; }
.box-card { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
.box-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; margin-bottom: 8px; }
.box-code { font-size: 16px; color: #173c32; }
.box-name { display: block; font-size: 12px; color: var(--muted); margin-top: 2px; }
.badge { display: inline-block; padding: 3px 10px; border-radius: 12px; font-size: 12px; white-space: nowrap; }
.badge-green { background: #dcfce7; color: #166534; }
.badge-red { background: #fee2e2; color: #991b1b; }
.box-meta { margin: 0 0 8px; display: grid; grid-template-columns: 86px 1fr; gap: 4px 10px; font-size: 12.5px; }
.box-meta dt { color: var(--muted); }
.box-meta dd { margin: 0; line-height: 1.6; }
.chain-mini { list-style: none; margin: 6px 0; padding: 8px 10px; background: #f6f8f6; border-radius: 8px; }
.chain-mini li { font-size: 12px; line-height: 1.7; padding: 3px 0; border-bottom: 1px dashed #dde5df; }
.chain-mini li:last-child { border-bottom: none; }
.chain-time { font-family: monospace; color: #7a8a80; margin-right: 6px; font-size: 11px; }
.chain-type { color: #175849; margin-right: 6px; }
.chain-actor { color: #344e40; margin-right: 6px; }
.chain-text { color: #50665e; }
.box-note { font-size: 12px; color: #8a6d3b; background: #fdf6ec; border-radius: 6px; padding: 8px 10px; margin: 8px 0 0; line-height: 1.6; }
.sub { font-size: 11.5px; color: var(--muted); margin-top: 2px; line-height: 1.5; }
.muted { color: #94a3b8; font-size: 12.5px; }
.transfer-table td { vertical-align: top; }
.row-conflict { background: #fff8f0; }
.row-seal { background: #fffdf5; }
.seal-badge, .state-badge { display: inline-block; padding: 2px 9px; border-radius: 10px; font-size: 12px; font-weight: 600; white-space: nowrap; }
.seal-ok { background: #dcfce7; color: #166534; }
.seal-wait { background: #fef3c7; color: #92400e; }
.seal-missing { background: #fee2e2; color: #991b1b; }
.state-badge { background: #e6ede7; color: #344e40; }
.state-badge[data-state='交件待确认'], .state-badge[data-state='领取冲突'] { background: #fef3c7; color: #92400e; }
.state-badge[data-state='领取冲突'] { background: #fee2e2; color: #991b1b; }
.state-badge[data-state='已接收'] { background: #dcfce7; color: #166534; }
.state-badge[data-state='封签待核'], .state-badge[data-state='补证待复核'] { background: #fef3c7; color: #92400e; }
.state-badge[data-state='已交还待转交'] { background: #e0e7ff; color: #3730a3; }
.state-note { max-width: 260px; }
.owner-tag { font-weight: 700; color: #175849; font-size: 13px; }
.action-primary-link { font-weight: 700; color: #175849 !important; }
.action-warn { color: #b42318 !important; }
.bench-pane h3 { margin: 18px 0 12px; font-size: 18px; }
.pane-subtitle { margin: 22px 0 10px; font-size: 15px; color: #173c32; }
.panel-empty { background: #fff; border: 1px dashed var(--border); border-radius: 10px; padding: 22px; }
.handover-card { background: #fff; border: 1px solid var(--border); border-left: 4px solid #b45309; border-radius: 10px; padding: 14px 16px; margin-bottom: 12px; }
.ho-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.ho-line { font-size: 13px; line-height: 1.7; margin: 4px 0; }
.ho-route { font-size: 12px; color: var(--muted); background: #f6f8f6; border-radius: 6px; padding: 8px 10px; line-height: 1.7; margin: 6px 0 10px; }
.warn-btn { border-color: #d98a8a; color: #991b1b; }
.bench-actions { flex-wrap: wrap; gap: 6px; }
.ok-text { color: #166534; font-weight: 600; font-size: 12.5px; }
.warn-text { color: #b42318; font-weight: 600; font-size: 12.5px; }
.bench-hint { font-size: 12.5px; color: #8a6d3b; background: #fdf6ec; border: 1px solid #f0e0c0; border-radius: 8px; padding: 10px 14px; line-height: 1.7; }
.dup-panel { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; margin: 14px 0; }
.dup-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.dup-head h4 { margin: 0; font-size: 15px; color: #173c32; }
.dup-desc { font-size: 12.5px; color: var(--muted); line-height: 1.7; margin: 8px 0 12px; }
.dup-alert {
  background: #fdecec; border: 1px solid #f0b4b4; color: #991b1b; border-radius: 8px;
  padding: 10px 14px; font-size: 12.5px; line-height: 1.8; margin-bottom: 12px;
}
.dup-dup-item { display: inline-block; background: #fee2e2; border-radius: 4px; padding: 1px 8px; margin: 2px 6px 2px 0; font-family: monospace; }
.dup-reasons { font-size: 12px; color: #50665e; line-height: 1.6; max-width: 320px; }
.trace-search { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px; margin-bottom: 14px; }
.trace-search label { flex: 1 1 280px; }
.trace-search label span { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; }
.trace-search input { width: 100%; border: 1px solid #9eafa4; border-radius: 6px; padding: 8px 10px; font: inherit; }
.chip { min-height: 36px; padding: 4px 12px; font-size: 12px; }
.receiver-card {
  display: flex; flex-direction: column; gap: 4px; background: linear-gradient(135deg, #e7f6ec, #f3f9f0);
  border: 1px solid #9bd3b0; border-radius: 10px; padding: 16px 18px; margin-bottom: 14px; font-size: 13px;
}
.receiver-label { color: #166534; font-size: 12px; letter-spacing: 0.1em; }
.receiver-group { font-size: 22px; color: #14532d; }
.trace-sample-card { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px; margin-bottom: 12px; }
.trace-sample-card header { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
.trace-chain { list-style: none; margin: 0; padding: 0; }
.trace-chain li { font-size: 12.5px; line-height: 1.7; padding: 5px 0; border-bottom: 1px dashed #e3e9e4; }
.trace-chain li:last-child { border-bottom: none; }
.target-line { font-size: 12.5px; color: #991b1b; }
.target-line.satisfied { color: #166534; }
.gate-reasons { margin: 6px 0 0; padding-left: 16px; font-size: 11.5px; color: #991b1b; line-height: 1.6; max-width: 260px; }
.receipt-card { background: #fff; border: 2px solid #175849; border-radius: 12px; padding: 18px 20px; margin-top: 18px; }
.receipt-card h4 { margin: 0 0 12px; color: #175849; }
.receipt-grid { display: grid; grid-template-columns: 120px 1fr; gap: 8px 14px; margin: 0; font-size: 13px; }
.receipt-grid dt { color: var(--muted); }
.receipt-grid dd { margin: 0; line-height: 1.7; }
.route-cell { max-width: 320px; font-size: 12px; color: #50665e; line-height: 1.6; }
.transfer-modal { width: min(640px, 100%); }
.modal-actions { justify-content: flex-end; margin-top: 12px; }
.transfer-modal textarea { width: 100%; border: 1px solid #9eafa4; border-radius: 6px; padding: 8px; font: inherit; resize: vertical; }
.transfer-modal select { width: 100%; border: 1px solid #9eafa4; border-radius: 6px; padding: 8px; font: inherit; background: #fff; }
.detail-head { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; font-size: 14px; }
.detail-chain { list-style: none; margin: 0 0 12px; padding: 0; max-height: 300px; overflow-y: auto; }
.detail-chain li { font-size: 12.5px; line-height: 1.7; padding: 6px 0; border-bottom: 1px dashed #e3e9e4; }
.detail-record { font-size: 12.5px; line-height: 1.7; padding: 4px 0; }
@media (max-width: 720px) {
  .box-grid { grid-template-columns: 1fr; }
  .receipt-grid { grid-template-columns: 1fr; }
  .receipt-grid dt { margin-top: 6px; }
}
</style>

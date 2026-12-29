<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import CardSelect, { type CardSelectOption } from './CardSelect.vue'
import type {
  KgSummary,
  PredictionEntity,
  PredictionTask,
  PredictionTaskSummary,
  PredictionTestSample,
  UkgModelOption,
} from '../types'

const emit = defineEmits<{
  (event: 'open-upload' | 'open-graph'): void
  (event: 'recommend-pair', payload: { first: string; second: string }): void
}>()

const summary = ref<KgSummary | null>(null)
const selectedDatasetId = ref<number>(0)
const ukgModels = ref<UkgModelOption[]>([])
const selectedModel = ref<string>('UKGE')
const loadedModel = ref<string>('UKGE')
const testSamples = ref<PredictionTestSample[]>([])

const tasks = ref<PredictionTaskSummary[]>([])
const loading = ref(true)
const busy = ref(false)
const runningTaskId = ref<number | null>(null)
const error = ref('')
const notice = ref('')

// Create task modal
const createOpen = ref(false)
const formError = ref('')
const formDataset = ref<number>(0)
const formSummary = ref<KgSummary | null>(null)
const formName = ref('')
const formModel = ref('UKGE')
const formRelation = ref('')
const formLimit = ref(10)
const entitySearch = ref('')
const entities = ref<PredictionEntity[]>([])
const chosenEntity = ref<PredictionEntity | null>(null)
let searchTimer: ReturnType<typeof setTimeout> | undefined

// View structured prediction result modal (NO LLM natural-language explanation!)
const viewOpen = ref(false)
const viewedTask = ref<PredictionTask | null>(null)
const deleteTarget = ref<PredictionTaskSummary | null>(null)

const visibleTasks = computed(() =>
  selectedDatasetId.value ? tasks.value.filter(t => t.dataset_id === selectedDatasetId.value) : tasks.value,
)
const activeDataset = computed(() =>
  summary.value?.datasets.find(d => d.id === selectedDatasetId.value) ?? summary.value?.dataset ?? null,
)
const activeModelMeta = computed(() =>
  ukgModels.value.find(m => m.id === loadedModel.value) ?? ukgModels.value[0] ?? null,
)
const datasetCardOptions = computed<CardSelectOption[]>(() =>
  (summary.value?.datasets ?? []).map(ds => ({
    value: ds.id,
    label: ds.name,
    badge: ds.id === selectedDatasetId.value ? '已选中' : '已导入',
    meta: `营养食谱三元组 · ${ds.triple_count} 条`,
    sub: `${ds.filename} · ${ds.source}`,
  })),
)
const modelCardOptions = computed<CardSelectOption[]>(() =>
  ukgModels.value.map(m => ({
    value: m.id,
    label: m.name,
    badge: m.id === loadedModel.value ? '已加载' : m.paper,
    meta: `${m.paper} · UKG 链接预测模型`,
    sub: m.desc,
  })),
)

function selectDatasetById(val: string | number): void {
  const id = Number(val)
  selectedDatasetId.value = id
  error.value = ''
  notice.value = ''
  void loadTestSet(id).catch(cause => {
    error.value = cause instanceof Error ? cause.message : '切换测试集失败'
  })
}

function selectModelById(val: string | number): void {
  const m = String(val)
  selectedModel.value = m
  loadedModel.value = m
  formModel.value = m
  error.value = ''
  notice.value = `已加载 UKG 链接预测深度学习模型「${m}」，可在下方测试集与任务列表中直接执行预测。`
}

async function selectFormDatasetById(val: string | number): Promise<void> {
  formDataset.value = Number(val)
  formSummary.value = await api.kgSummary(formDataset.value)
  formRelation.value = formSummary.value.relation_types?.[0]?.name ?? ''
  chosenEntity.value = null
  await refreshEntities()
}

async function loadTestSet(datasetId?: number): Promise<void> {
  const ts = await api.predictionTestSet(datasetId)
  ukgModels.value = ts.models
  testSamples.value = ts.samples
}

async function init(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const [kg, allTasks] = await Promise.all([api.kgSummary(), api.predictionTasks()])
    summary.value = kg
    tasks.value = allTasks
    if (kg.available && kg.datasets.length) {
      // Default to dataset that has tasks or first nutrition KG dataset
      const dsWithTasks = kg.datasets.find(d => allTasks.some(t => t.dataset_id === d.id))
      selectedDatasetId.value = (dsWithTasks ?? kg.datasets[0]!).id
      await loadTestSet(selectedDatasetId.value)
    } else {
      await loadTestSet()
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '链接预测数据加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(init)

async function openCreateModal(): Promise<void> {
  createOpen.value = true
  formError.value = ''
  formDataset.value = selectedDatasetId.value || (summary.value?.dataset?.id ?? 0)
  formModel.value = loadedModel.value
  formSummary.value = await api.kgSummary(formDataset.value)
  formRelation.value = formSummary.value.relation_types?.find(r => r.name.includes('搭配') || r.name === '包含食材')?.name
    ?? formSummary.value.relation_types?.[0]?.name ?? ''
  formName.value = ''
  formLimit.value = 10
  entitySearch.value = ''
  chosenEntity.value = null
  await refreshEntities()
}

async function refreshEntities(): Promise<void> {
  if (!formDataset.value || !formRelation.value) { entities.value = []; return }
  try {
    entities.value = await api.predictionEntities(formDataset.value, entitySearch.value, formRelation.value)
  } catch (cause) {
    formError.value = cause instanceof Error ? cause.message : '加载候选实体失败'
  }
}

watch(entitySearch, () => {
  if (!createOpen.value) return
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { void refreshEntities() }, 200)
})

watch(formRelation, () => {
  if (!createOpen.value) return
  chosenEntity.value = null
  void refreshEntities()
})

async function createTask(): Promise<void> {
  formError.value = ''
  if (!formName.value.trim()) { formError.value = '请输入任务名称'; return }
  if (!chosenEntity.value) { formError.value = '请选择待补全的头实体'; return }
  if (!formRelation.value) { formError.value = '请选择预测关系'; return }
  busy.value = true
  try {
    await api.createPredictionTask(
      formName.value.trim(),
      formDataset.value,
      chosenEntity.value.name,
      chosenEntity.value.type,
      formRelation.value,
      formLimit.value,
      formModel.value,
      false, // Create in 'pending' state so user clicks 【开始】 in the task table
    )
    tasks.value = await api.predictionTasks()
    selectedDatasetId.value = formDataset.value
    await loadTestSet(formDataset.value)
    createOpen.value = false
    notice.value = `已创建链接预测任务「${formName.value.trim()}」（待执行），点击操作列【开始】即可运行 ${formModel.value} 预测。`
  } catch (cause) {
    formError.value = cause instanceof Error ? cause.message : '创建任务失败'
  } finally {
    busy.value = false
  }
}

async function startTask(item: PredictionTaskSummary): Promise<void> {
  runningTaskId.value = item.id
  error.value = ''
  try {
    const res = await api.runPredictionTask(item.id)
    tasks.value = await api.predictionTasks()
    notice.value = `任务「${item.name}」已使用 ${res.model_name || loadedModel.value} 执行完成，共补全 ${res.candidates.length} 条候选实体。`
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '执行链接预测任务失败'
  } finally {
    runningTaskId.value = null
  }
}

async function viewTask(item: PredictionTaskSummary): Promise<void> {
  error.value = ''
  try {
    viewedTask.value = await api.predictionTask(item.id)
    viewOpen.value = true
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '加载预测结果失败'
  }
}

async function confirmDeleteTask(): Promise<void> {
  if (!deleteTarget.value || busy.value) return
  busy.value = true
  const removed = deleteTarget.value.name
  try {
    tasks.value = await api.deletePredictionTask(deleteTarget.value.id)
    if (viewedTask.value?.id === deleteTarget.value.id) {
      viewOpen.value = false
      viewedTask.value = null
    }
    deleteTarget.value = null
    notice.value = `已删除链接预测任务「${removed}」。`
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '删除任务失败'
    deleteTarget.value = null
  } finally {
    busy.value = false
  }
}

function quickCreateFromSample(sample: PredictionTestSample): void {
  if (!selectedDatasetId.value) return
  formDataset.value = selectedDatasetId.value
  formModel.value = loadedModel.value
  formName.value = `${sample.head}·${sample.relation}补全任务`
  formRelation.value = sample.relation
  chosenEntity.value = { name: sample.head, type: sample.head_type, degree: 1 }
  createOpen.value = true
  void api.kgSummary(selectedDatasetId.value).then(s => {
    formSummary.value = s
    void refreshEntities()
  })
}

function fmtScore(value: number): string { return value.toFixed(3) }
function fmtDate(value: string): string {
  return value ? value.replace('T', ' ').slice(0, 16) : ''
}
</script>

<template>
  <div class="ukg-page">
    <header class="ukg-header">
      <div>
        <p class="ukg-eyebrow">INGREDIENT PAIRING PREDICTION &amp; RECIPE COMPLETION</p>
        <h2>食材搭配预测</h2>
        <p>默认加载营养食谱数据集与 UKG 图谱推理深度学习模型，在测试集上以任务方式执行食材搭配预测与食谱补全。</p>
      </div>
      <div class="ukg-head-ops">
        <button class="ukg-light-btn" type="button" @click="emit('open-graph')">查看关系图谱 ↗</button>
        <button v-if="summary?.available" class="ukg-primary-btn" type="button" @click="openCreateModal">＋ 创建任务</button>
      </div>
    </header>

    <p v-if="error" class="ukg-alert err" role="alert">{{ error }}</p>
    <p v-if="notice" class="ukg-alert ok" role="status">{{ notice }}</p>

    <div v-if="loading" class="ukg-empty">正在加载食材搭配预测数据集与 UKG 模型…</div>
    <div v-else-if="!summary?.available" class="ukg-empty">
      <h3>请先在“营养食谱知识管理”中导入图谱数据集</h3>
      <button class="ukg-primary-btn" type="button" @click="emit('open-upload')">前往数据管理 →</button>
    </div>

    <template v-else>
      <!-- 输入条件：1) 默认链接预测数据集 + 2) 加载 UKG 链接预测深度学习模型 -->
      <section class="ukg-card ukg-input-card">
        <div class="ukg-card-head">
          <div class="ukg-title-row">
            <span class="ukg-step">01</span>
            <div>
              <h3>输入条件：搭配预测数据集与 UKG 深度学习模型</h3>
              <p>选择用于食材搭配预测的营养食谱图谱数据集，并加载不确定性知识图谱（UKG）推理深度学习模型。</p>
            </div>
          </div>
          <span class="ukg-model-pill">● 已加载模型：{{ loadedModel }}（{{ activeModelMeta?.paper || 'UKG' }}）</span>
        </div>

        <div class="ukg-input-stack">
          <div class="ukg-input-box">
            <div class="ukg-input-label-row">
              <strong>（1）食材搭配预测数据集</strong>
              <small v-if="activeDataset">当前数据集来源：{{ activeDataset.source }} · {{ activeDataset.imported_at.slice(0, 10) }}</small>
            </div>
            <CardSelect
              :model-value="selectedDatasetId"
              :options="datasetCardOptions"
              variant="cards"
              :columns="3"
              aria-label="选择链接预测数据集"
              @update:model-value="selectDatasetById"
            />
          </div>

          <div class="ukg-input-box">
            <div class="ukg-input-label-row">
              <strong>（2）UKG 搭配预测深度学习模型</strong>
              <small>{{ activeModelMeta?.desc || '点击卡片即可加载对应的不确定性知识图谱深度学习推理模型' }}</small>
            </div>
            <CardSelect
              :model-value="loadedModel"
              :options="modelCardOptions"
              variant="cards"
              :columns="4"
              aria-label="选择并加载 UKG 链接预测模型"
              @update:model-value="selectModelById"
            />
          </div>
        </div>

        <!-- 测试集样本展示：<食材/食谱, 关系, ?, 置信度> -->
        <div class="ukg-testset-box">
          <div class="ukg-testset-head">
            <strong>测试集数据样本（典型查询格式：&lt;食材/食谱, 关系, ?, 置信度&gt;）</strong>
            <span>共抽样 {{ testSamples.length }} 条测试查询 · 点击“建任务”可快速创建实体补全任务</span>
          </div>
          <div class="ukg-testset-grid">
            <div v-for="s in testSamples.slice(0, 6)" :key="s.id" class="ukg-sample-chip">
              <code>{{ s.query_text }}</code>
              <button type="button" @click="quickCreateFromSample(s)">建任务</button>
            </div>
          </div>
        </div>
      </section>

      <!-- 任务管理表格（对标盛老师参考图） -->
      <section class="ukg-card">
        <div class="ukg-card-head">
          <div class="ukg-title-row">
            <span class="ukg-step">02</span>
            <div>
              <h3>食材搭配预测任务列表</h3>
              <p>管理并执行当前数据集下的食材搭配预测任务：点击【开始】执行任务，完成后点击【查看】检查预测补全结果。</p>
            </div>
          </div>
          <button class="ukg-primary-btn" type="button" @click="openCreateModal">＋ 创建任务</button>
        </div>

        <div class="ukg-table-wrap">
          <table class="ukg-table">
            <thead>
              <tr>
                <th>任务名称</th>
                <th>测试数据集</th>
                <th>待补全测试查询</th>
                <th>UKG 模型</th>
                <th>状态</th>
                <th>进度</th>
                <th>补全实体数</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in visibleTasks" :key="item.id">
                <td>
                  <strong>{{ item.name }}</strong>
                  <small>{{ fmtDate(item.created_at) }}</small>
                </td>
                <td>{{ item.dataset_name }}</td>
                <td><code class="ukg-query-code">&lt;{{ item.target_name }}, {{ item.relation }}, ?&gt;</code></td>
                <td><span class="ukg-model-tag">{{ item.model_name || 'UKGE' }}</span></td>
                <td>
                  <span class="ukg-status-pill" :class="item.status === 'pending' ? 'pending' : 'done'">
                    {{ item.status === 'pending' ? '待执行' : '已执行' }}
                  </span>
                </td>
                <td>
                  <div class="ukg-prog-wrap">
                    <div class="ukg-prog-track">
                      <i :style="{ width: (item.progress ?? (item.status === 'pending' ? 0 : 100)) + '%' }"></i>
                    </div>
                    <b>{{ item.progress ?? (item.status === 'pending' ? 0 : 100) }}%</b>
                  </div>
                </td>
                <td class="ukg-num">{{ item.status === 'pending' ? '—' : item.candidate_count }}</td>
                <td class="ukg-ops">
                  <button
                    v-if="item.status === 'pending'"
                    class="ukg-op start"
                    type="button"
                    :disabled="runningTaskId === item.id"
                    @click="startTask(item)"
                  >{{ runningTaskId === item.id ? '执行中…' : '开始' }}</button>
                  <button
                    class="ukg-op view"
                    type="button"
                    :disabled="item.status === 'pending'"
                    @click="viewTask(item)"
                  >查看</button>
                  <button
                    class="ukg-op del"
                    type="button"
                    @click="deleteTarget = item"
                  >删除</button>
                </td>
              </tr>
              <tr v-if="!visibleTasks.length">
                <td colspan="8" class="ukg-table-empty">当前数据集暂无食材搭配预测任务，请点击右上角“＋ 创建任务”或上方测试集样本中的“建任务”。</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>

    <!-- 创建链接预测任务弹窗 -->
    <div v-if="createOpen" class="ukg-backdrop" @click.self="createOpen = false">
      <section class="ukg-modal" role="dialog" aria-modal="true" aria-labelledby="ukg-create-title">
        <div class="ukg-modal-head">
          <div>
            <span>INGREDIENT PAIRING PREDICTION · 新建任务</span>
            <h3 id="ukg-create-title">创建食材搭配预测任务</h3>
          </div>
          <button type="button" aria-label="关闭" @click="createOpen = false">×</button>
        </div>
        <div class="ukg-modal-body">
          <label>
            <span class="ukg-lbl">任务名称 <b>*</b></span>
            <input v-model="formName" maxlength="100" placeholder="例如：羽衣甘蓝推荐搭配实体补全">
          </label>
          <div class="ukg-row-2">
            <div class="ukg-field">
              <span class="ukg-lbl">搭配预测数据集 <b>*</b></span>
              <CardSelect
                :model-value="formDataset"
                :options="datasetCardOptions"
                variant="popover"
                :columns="1"
                aria-label="选择任务数据集"
                @update:model-value="selectFormDatasetById"
              />
            </div>
            <label>
              <span class="ukg-lbl">UKG 预测模型 <b>*</b></span>
              <select v-model="formModel">
                <option v-for="m in ukgModels" :key="m.id" :value="m.id">{{ m.name }}（{{ m.paper }}）</option>
              </select>
            </label>
          </div>
          <div class="ukg-row-2">
            <label>
              <span class="ukg-lbl">待预测关系 <b>*</b></span>
              <select v-model="formRelation">
                <option v-for="r in formSummary?.relation_types ?? []" :key="r.name" :value="r.name">{{ r.name }}（{{ r.count }} 条）</option>
              </select>
            </label>
            <label>
              <span class="ukg-lbl">最多返回补全实体数</span>
              <select v-model.number="formLimit">
                <option :value="5">Top-5</option>
                <option :value="10">Top-10</option>
                <option :value="20">Top-20</option>
              </select>
            </label>
          </div>
          <label>
            <span class="ukg-lbl">选择待补全头实体（构成 &lt;头实体, 关系, ?&gt;）<b>*</b></span>
            <input v-model="entitySearch" placeholder="输入食材或食谱名称筛选">
          </label>
          <div class="ukg-entity-list">
            <button
              v-for="e in entities"
              :key="e.type + '::' + e.name"
              type="button"
              :class="{ active: chosenEntity?.name === e.name && chosenEntity?.type === e.type }"
              @click="chosenEntity = e"
            >
              <span><strong>{{ e.name }}</strong><small>{{ e.type }} · 度数 {{ e.degree }}</small></span>
              <em>{{ chosenEntity?.name === e.name && chosenEntity?.type === e.type ? '已选' : '选择' }}</em>
            </button>
            <p v-if="!entities.length" class="ukg-empty-inline">该关系下暂无匹配实体。</p>
          </div>
          <p v-if="formError" class="ukg-alert err">{{ formError }}</p>
        </div>
        <div class="ukg-modal-foot">
          <button class="ukg-light-btn" type="button" @click="createOpen = false">取消</button>
          <button class="ukg-primary-btn" type="button" :disabled="busy" @click="createTask">{{ busy ? '创建中…' : '创建待执行任务' }}</button>
        </div>
      </section>
    </div>

    <!-- 【查看】预测补全结果弹窗（纯 UKG 深度学习预测结果表，无 LLM 解释页） -->
    <div v-if="viewOpen && viewedTask" class="ukg-backdrop" @click.self="viewOpen = false">
      <section class="ukg-modal ukg-modal-wide" role="dialog" aria-modal="true" aria-labelledby="ukg-view-title">
        <div class="ukg-modal-head">
          <div>
            <span>UKG 预测结果 · 任务 {{ viewedTask.id }}</span>
            <h3 id="ukg-view-title">{{ viewedTask.name }}</h3>
          </div>
          <button type="button" aria-label="关闭" @click="viewOpen = false">×</button>
        </div>
        <div class="ukg-modal-body">
          <div class="ukg-res-meta">
            <div><span>数据集</span><strong>{{ viewedTask.dataset.name }}</strong></div>
            <div><span>UKG 模型</span><strong>{{ viewedTask.model_name || 'UKGE' }}</strong></div>
            <div><span>测试查询</span><strong>&lt;{{ viewedTask.target_name }}, {{ viewedTask.relation }}, ?&gt;</strong></div>
            <div><span>补全候选数</span><strong>{{ viewedTask.candidates.length }} 条</strong></div>
          </div>

          <div class="ukg-table-wrap">
            <table class="ukg-table">
              <thead>
                <tr>
                  <th>排名</th>
                  <th>补全后四元组</th>
                  <th>预测尾实体</th>
                  <th>实体类型</th>
                  <th>预测置信度</th>
                  <th>状态</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="c in viewedTask.candidates" :key="c.rank">
                  <td class="ukg-num"><b>{{ String(c.rank).padStart(2, '0') }}</b></td>
                  <td><code class="ukg-query-code">&lt;{{ viewedTask.target_name }}, {{ viewedTask.relation }}, {{ c.tail }}, {{ fmtScore(c.score) }}&gt;</code></td>
                  <td><strong>{{ c.tail }}</strong></td>
                  <td>{{ c.tail_type }}</td>
                  <td class="ukg-num"><b class="ukg-score-txt">{{ fmtScore(c.score) }}</b></td>
                  <td><span class="ukg-status-pill done">{{ c.status }}</span></td>
                </tr>
                <tr v-if="!viewedTask.candidates.length">
                  <td colspan="6" class="ukg-table-empty">{{ viewedTask.note }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <div class="ukg-modal-foot">
          <button class="ukg-light-btn" type="button" @click="viewOpen = false">关闭</button>
        </div>
      </section>
    </div>

    <!-- 删除任务确认对话框 -->
    <div v-if="deleteTarget" class="ukg-backdrop" @click.self="deleteTarget = null">
      <section class="ukg-modal ukg-modal-sm" role="dialog" aria-modal="true">
        <div class="ukg-modal-head">
          <h3>确认删除链接预测任务？</h3>
          <button type="button" @click="deleteTarget = null">×</button>
        </div>
        <div class="ukg-modal-body">
          <p class="ukg-del-text">确认移除链接预测任务 <strong>{{ deleteTarget.name }}</strong>（查询 <code>&lt;{{ deleteTarget.target_name }}, {{ deleteTarget.relation }}, ?&gt;</code>）？删除后无法恢复。</p>
        </div>
        <div class="ukg-modal-foot">
          <button class="ukg-light-btn" type="button" @click="deleteTarget = null">取消</button>
          <button class="ukg-danger-btn" type="button" :disabled="busy" @click="confirmDeleteTask">{{ busy ? '删除中…' : '确认删除' }}</button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.ukg-page{display:grid;gap:18px;color:#513440}
.ukg-header{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
.ukg-eyebrow{margin:0;font-size:11px;font-weight:800;letter-spacing:.16em;color:#513440}
.ukg-header h2{margin:6px 0 6px;font-size:26px;color:#513440}
.ukg-header p{margin:0;font-size:13.5px;color:#513440}
.ukg-head-ops{display:flex;gap:10px;flex-wrap:wrap}
.ukg-primary-btn{border:0;border-radius:10px;background:#a0446b;color:#fff;padding:10px 18px;font-size:13px;font-weight:700;cursor:pointer}
.ukg-primary-btn:hover:not(:disabled){background:#654552}
.ukg-primary-btn:disabled{opacity:.55;cursor:not-allowed}
.ukg-light-btn{border:1px solid #efdee5;border-radius:10px;background:#fff;color:#654552;padding:9px 14px;font-size:13px;font-weight:700;cursor:pointer}
.ukg-light-btn:hover{background:#fcf5f7}
.ukg-danger-btn{border:0;border-radius:10px;background:#c63e3e;color:#fff;padding:9px 16px;font-size:13px;font-weight:700;cursor:pointer}
.ukg-alert{margin:0;padding:11px 14px;border-radius:10px;font-size:13px;font-weight:600}
.ukg-alert.ok{background:#e7f4fb;color:#0f5d87;border:1px solid #bce0f3}
.ukg-alert.err{background:#fdeeee;color:#a53030;border:1px solid #f4c7c7}
.ukg-empty{background:#fff;border:1px dashed #d8b3c3;border-radius:16px;padding:38px;text-align:center;color:#513440}
.ukg-card{background:#fff;border:1px solid #efdee5;border-radius:16px;padding:22px;display:grid;gap:16px;box-shadow:0 8px 24px #5134400a}
.ukg-card-head{display:flex;justify-content:space-between;align-items:flex-start;gap:14px;flex-wrap:wrap}
.ukg-title-row{display:flex;align-items:flex-start;gap:12px}
.ukg-step{display:inline-grid;place-items:center;min-width:34px;height:34px;border-radius:10px;background:#fcf5f7;color:#513440;font-size:12px;font-weight:800;flex:none}
.ukg-title-row h3{margin:0 0 4px;font-size:18px;color:#513440}
.ukg-title-row p{margin:0;font-size:13px;color:#513440}
.ukg-model-pill{padding:6px 12px;border-radius:999px;background:#fcf5f7;border:1px solid #d8b3c3;color:#654552;font-size:12.5px;font-weight:700}
.ukg-input-stack{display:grid;gap:14px}
.ukg-input-label-row{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:4px}
.ukg-input-label-row strong{font-size:13.5px;color:#000000}
.ukg-field{display:grid;gap:6px;font-size:13px;font-weight:700;color:#513440}
.ukg-input-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.ukg-input-box{background:#fffafb;border:1px solid #efdee5;border-radius:12px;padding:14px 16px;display:grid;gap:7px}
.ukg-input-box label{display:grid;gap:7px;font-size:13px;font-weight:700;color:#513440}
.ukg-input-box select{width:100%;padding:9px 11px;border:1px solid #d8b3c3;border-radius:9px;background:#fff;color:#513440;font-size:13px}
.ukg-input-box small{font-size:12px;color:#513440}
.ukg-model-row{display:flex;gap:8px}
.ukg-load-btn{border:1px solid #513440;border-radius:9px;background:#a0446b;color:#fff;padding:0 14px;font-size:12.5px;font-weight:700;cursor:pointer;white-space:nowrap}
.ukg-load-btn:disabled{opacity:.65}
.ukg-testset-box{background:#fffafb;border:1px solid #efdee5;border-radius:12px;padding:13px 15px;display:grid;gap:10px}
.ukg-testset-head{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;font-size:12.5px}
.ukg-testset-head strong{color:#654552}
.ukg-testset-head span{color:#513440}
.ukg-testset-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px}
.ukg-sample-chip{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 10px;border-radius:9px;background:#fff;border:1px solid #efdee5}
.ukg-sample-chip code{font-size:12px;color:#000000;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ukg-sample-chip button{border:1px solid #513440;border-radius:6px;background:#fcf5f7;color:#654552;padding:3px 8px;font-size:11.5px;font-weight:700;cursor:pointer;flex:none}
.ukg-sample-chip button:hover{background:#a0446b;color:#fff}
.ukg-table-wrap{width:100%;overflow-x:auto}
.ukg-table{width:100%;border-collapse:collapse;font-size:13px;min-width:860px}
.ukg-table thead th{background:#a0446b;color:#ffffff;font-weight:700;padding:12px 11px;text-align:left;white-space:nowrap}
.ukg-table thead th:first-child{border-radius:10px 0 0 0}
.ukg-table thead th:last-child{border-radius:0 10px 0 0}
.ukg-table tbody td{padding:12px 11px;border-bottom:1px solid #fcf5f7;color:#513440;vertical-align:middle}
.ukg-table tbody td strong{display:block;color:#000000;font-size:13.5px}
.ukg-table tbody td small{display:block;color:#513440;font-size:11.5px;margin-top:2px}
.ukg-query-code{display:inline-block;padding:3px 8px;border-radius:6px;background:#fcf5f7;border:1px solid #efdee5;color:#000000;font-size:12px;font-weight:700}
.ukg-model-tag{display:inline-block;padding:3px 9px;border-radius:999px;background:#fcf5f7;color:#654552;font-weight:700;font-size:12px}
.ukg-status-pill{display:inline-block;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:700}
.ukg-status-pill.pending{background:#fcf5f7;color:#513440;border:1px solid #d8b3c3}
.ukg-status-pill.done{background:#fcf5f7;color:#513440;border:1px solid #d8b3c3}
.ukg-prog-wrap{display:flex;align-items:center;gap:8px;min-width:110px}
.ukg-prog-track{flex:1;height:10px;border-radius:999px;background:#fcf5f7;overflow:hidden}
.ukg-prog-track i{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,#513440,#806572)}
.ukg-prog-wrap b{font-size:12px;color:#000000;min-width:34px;text-align:right}
.ukg-num{font-variant-numeric:tabular-nums;color:#000000;font-weight:700}
.ukg-ops{display:flex;gap:6px;white-space:nowrap}
.ukg-op{border:0;border-radius:7px;padding:5px 11px;font-size:12px;font-weight:700;cursor:pointer}
.ukg-op.start{background:#654552;color:#fff}
.ukg-op.start:hover:not(:disabled){background:#a0446b}
.ukg-op.view{background:#a0446b;color:#fff}
.ukg-op.view:hover:not(:disabled){background:#654552}
.ukg-op.del{background:#d94848;color:#fff}
.ukg-op.del:hover{background:#bc3838}
.ukg-op:disabled{opacity:.42;cursor:not-allowed}
.ukg-table-empty{text-align:center;padding:26px;color:#513440}
.ukg-backdrop{position:fixed;inset:0;z-index:1000;background:#a0446b66;display:grid;place-items:center;padding:20px;overflow-y:auto}
.ukg-modal{width:min(620px,100%);background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 24px 60px #51344038}
.ukg-modal-wide{width:min(840px,100%)}
.ukg-modal-wide .ukg-table{min-width:0}
.ukg-modal-sm{width:min(450px,100%)}
.ukg-modal-head{display:flex;justify-content:space-between;align-items:center;padding:15px 22px;border-bottom:1px solid #fcf5f7;background:#fffafb}
.ukg-modal-head span{display:block;font-size:11px;font-weight:800;color:#513440;letter-spacing:.08em}
.ukg-modal-head h3{margin:2px 0 0;font-size:18px;color:#513440}
.ukg-modal-head button{border:0;background:transparent;font-size:24px;color:#513440;cursor:pointer}
.ukg-modal-body{padding:18px 22px;display:grid;gap:12px}
.ukg-modal-body label{display:grid;gap:5px;font-size:13px;font-weight:700;color:#513440}
.ukg-lbl{display:inline-flex;align-items:center;gap:4px}
.ukg-lbl b{color:#c63b3b}
.ukg-modal-body input,.ukg-modal-body select{width:100%;padding:8px 11px;border:1px solid #efdee5;border-radius:8px;font-size:13px;color:#513440;background:#fff;box-sizing:border-box}
.ukg-row-2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.ukg-entity-list{max-height:175px;overflow-y:auto;display:grid;gap:6px;padding:6px;border:1px solid #efdee5;border-radius:10px;background:#fffafb}
.ukg-entity-list button{display:flex;justify-content:space-between;align-items:center;padding:7px 10px;border:1px solid #efdee5;border-radius:8px;background:#fff;cursor:pointer;text-align:left}
.ukg-entity-list button strong{display:block;font-size:13px;color:#000000}
.ukg-entity-list button small{display:block;font-size:11.5px;color:#513440}
.ukg-entity-list button em{font-style:normal;font-size:12px;font-weight:700;color:#513440}
.ukg-entity-list button.active{border-color:#513440;background:#fcf5f7}
.ukg-empty-inline{margin:8px 0;text-align:center;font-size:12.5px;color:#513440}
.ukg-res-meta{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;background:#fffafb;border:1px solid #efdee5;border-radius:10px;padding:12px}
.ukg-res-meta span{display:block;font-size:11.5px;color:#513440;font-weight:600}
.ukg-res-meta strong{display:block;font-size:13px;color:#000000;margin-top:2px}
.ukg-score-txt{color:#654552;font-size:13.5px}
.ukg-del-text{margin:0;font-size:13.5px;color:#513440;line-height:1.6}
.ukg-modal-foot{display:flex;justify-content:flex-end;gap:10px;padding:13px 22px;border-top:1px solid #fcf5f7;background:#fffafb}
@media(max-width:900px){.ukg-input-grid,.ukg-testset-grid,.ukg-res-meta,.ukg-row-2{grid-template-columns:1fr}}
</style>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../api'
import type { ModelCenterItem, ModelCenterResponse } from '../types'

const emit = defineEmits<{ (event: 'open-qa'): void }>()

const NUTRITION_TASK_PRESETS = [
  '营养估算',
  '健康评级',
  '食品实体识别',
  '食谱生成',
  '膳食推荐',
  '知识图谱对齐',
  '营养标签预测',
  '多模态食材识别',
  '营养师问答',
]

const data = ref<ModelCenterResponse | null>(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const busy = ref(false)

// 1) 营养领域 LLM 专用“添加”界面状态
const nutritionCreateOpen = ref(false)
// 2) 营养领域 LLM 专用“编辑配置”界面状态
const nutritionEditOpen = ref(false)
const nutritionEditTarget = ref<ModelCenterItem | null>(null)

// 3) 通用 API / 本地模型添加与编辑弹窗状态
const dialogOpen = ref(false)
const dialogMode = ref<'create' | 'edit'>('create')
const editingId = ref<number | null>(null)

const formError = ref('')
const deleteTarget = ref<ModelCenterItem | null>(null)
const search = ref('')

const nutritionForm = reactive({
  name: '',
  model_type: 'local' as 'api' | 'local',
  base_backbone: '',
  nutrition_tasks: '',
  provider: '营养领域 · HuggingFace',
  base_url: 'http://127.0.0.1:11434',
  api_key: '',
  source_ref: '',
  description: '',
  status: 'available' as 'available' | 'disabled',
  has_existing_key: false,
  existing_key_masked: '',
})

const form = reactive({
  name: '',
  model_type: '' as '' | 'api' | 'local',
  description: '',
  api_key: '',
  base_url: '',
  provider: '',
  status: 'available' as 'available' | 'disabled',
  has_existing_key: false,
  existing_key_masked: '',
})

function isNutritionDomain(item: ModelCenterItem): boolean {
  return Boolean(item.is_nutrition_llm || item.provider.startsWith('营养领域'))
}

function matchesKeyword(item: ModelCenterItem, kw: string): boolean {
  if (!kw) return true
  const haystack = [
    item.name,
    item.provider,
    item.description,
    item.base_backbone,
    item.nutrition_tasks,
    item.source_ref,
  ].join(' ').toLowerCase()
  if (haystack.includes(kw)) return true
  if ((kw === 'nutrition' || kw === 'nutri') && isNutritionDomain(item)) return true
  if (kw === 'food' && (item.name.toLowerCase().includes('food') || isNutritionDomain(item) && haystack.includes('食品'))) return true
  return false
}

const filteredNutrition = computed(() => {
  const kw = search.value.trim().toLowerCase()
  const list = data.value?.nutrition_models ?? (data.value?.items ?? []).filter(isNutritionDomain)
  return kw ? list.filter(m => matchesKeyword(m, kw)) : list
})

const filteredApi = computed(() => {
  const kw = search.value.trim().toLowerCase()
  const list = (data.value?.api_models ?? []).filter(m => !isNutritionDomain(m))
  return kw ? list.filter(m => matchesKeyword(m, kw)) : list
})

const filteredGeneralLocal = computed(() => {
  const kw = search.value.trim().toLowerCase()
  const list = (data.value?.local_models ?? []).filter(m => !isNutritionDomain(m))
  return kw ? list.filter(m => matchesKeyword(m, kw)) : list
})

const nutritionDomainCount = computed(() =>
  data.value?.summary.nutrition_domain_count ?? filteredNutrition.value.length,
)

const generalLocalCount = computed(() =>
  (data.value?.local_models ?? []).filter(m => !isNutritionDomain(m)).length,
)

function parseTasks(raw: string): string[] {
  return raw
    .split(/[,，、;；]/)
    .map(s => s.trim())
    .filter(Boolean)
}

function hasNutritionTask(task: string): boolean {
  return parseTasks(nutritionForm.nutrition_tasks).includes(task)
}

function toggleNutritionTask(task: string): void {
  const current = parseTasks(nutritionForm.nutrition_tasks)
  const idx = current.indexOf(task)
  if (idx >= 0) current.splice(idx, 1)
  else current.push(task)
  nutritionForm.nutrition_tasks = current.join(', ')
}

function isHttpUrl(url: string): boolean {
  return /^https?:\/\//i.test(url.trim())
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    data.value = await api.modelCenter()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '营养大模型中心加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)

// 打开界面 1：添加营养领域 LLM
function openNutritionCreate(): void {
  formError.value = ''
  nutritionEditOpen.value = false
  dialogOpen.value = false
  nutritionEditTarget.value = null
  nutritionForm.name = ''
  nutritionForm.model_type = 'local'
  nutritionForm.base_backbone = 'Llama-3-8B LoRA'
  nutritionForm.nutrition_tasks = '营养估算, 膳食推荐'
  nutritionForm.provider = '营养领域 · HuggingFace'
  nutritionForm.base_url = 'http://127.0.0.1:11434'
  nutritionForm.api_key = ''
  nutritionForm.source_ref = ''
  nutritionForm.description = ''
  nutritionForm.status = 'available'
  nutritionForm.has_existing_key = false
  nutritionForm.existing_key_masked = ''
  nutritionCreateOpen.value = true
}

// 打开界面 2：编辑营养领域 LLM 配置
function openNutritionEdit(item: ModelCenterItem): void {
  formError.value = ''
  nutritionCreateOpen.value = false
  dialogOpen.value = false
  nutritionEditTarget.value = item
  nutritionForm.name = item.name
  nutritionForm.model_type = item.model_type
  nutritionForm.base_backbone = item.base_backbone || ''
  nutritionForm.nutrition_tasks = item.nutrition_tasks || ''
  nutritionForm.provider = item.provider || '营养领域 · 本地微调'
  nutritionForm.base_url = item.base_url || (item.model_type === 'local' ? 'http://127.0.0.1:11434' : '')
  nutritionForm.api_key = ''
  nutritionForm.source_ref = item.source_ref || ''
  nutritionForm.description = item.description || ''
  nutritionForm.status = item.status
  nutritionForm.has_existing_key = item.has_api_key
  nutritionForm.existing_key_masked = item.api_key_masked
  nutritionEditOpen.value = true
}

function onNutritionTypeChange(): void {
  if (nutritionForm.model_type === 'api') {
    if (!nutritionForm.base_url || nutritionForm.base_url.includes('11434')) {
      nutritionForm.base_url = 'https://api.openai.com/v1'
    }
    if (!nutritionForm.provider || nutritionForm.provider.includes('本地')) {
      nutritionForm.provider = '营养领域 · API'
    }
  } else {
    if (!nutritionForm.base_url || nutritionForm.base_url.startsWith('https://')) {
      nutritionForm.base_url = 'http://127.0.0.1:11434'
    }
    if (!nutritionForm.provider || nutritionForm.provider.endsWith('API')) {
      nutritionForm.provider = '营养领域 · HuggingFace'
    }
  }
}

async function submitNutritionCreate(): Promise<void> {
  formError.value = ''
  if (!nutritionForm.name.trim()) {
    formError.value = '请输入营养领域模型名称'
    return
  }
  const providerVal = nutritionForm.provider.trim()
  const normalizedProvider = providerVal
    ? (providerVal.startsWith('营养领域') ? providerVal : `营养领域 · ${providerVal}`)
    : (nutritionForm.model_type === 'local' ? '营养领域 · 本地微调' : '营养领域 · API')
  busy.value = true
  try {
    await api.createModel({
      name: nutritionForm.name.trim(),
      model_type: nutritionForm.model_type,
      description: nutritionForm.description.trim(),
      api_key: nutritionForm.api_key.trim(),
      base_url: nutritionForm.base_url.trim(),
      provider: normalizedProvider,
      status: nutritionForm.status,
      is_nutrition_llm: true,
      base_backbone: nutritionForm.base_backbone.trim(),
      nutrition_tasks: nutritionForm.nutrition_tasks.trim(),
      source_ref: nutritionForm.source_ref.trim(),
    })
    notice.value = `已添加营养领域 LLM「${nutritionForm.name.trim()}」，现已在营养大模型中心与问答列表中生效。`
    nutritionCreateOpen.value = false
    await load()
  } catch (cause) {
    formError.value = cause instanceof Error ? cause.message : '添加营养领域模型失败'
  } finally {
    busy.value = false
  }
}

async function submitNutritionEdit(): Promise<void> {
  formError.value = ''
  if (!nutritionEditTarget.value) return
  if (!nutritionForm.name.trim()) {
    formError.value = '请输入营养领域模型名称'
    return
  }
  const providerVal = nutritionForm.provider.trim()
  const normalizedProvider = providerVal
    ? (providerVal.startsWith('营养领域') ? providerVal : `营养领域 · ${providerVal}`)
    : (nutritionForm.model_type === 'local' ? '营养领域 · 本地微调' : '营养领域 · API')
  busy.value = true
  try {
    await api.updateModel({
      id: nutritionEditTarget.value.id,
      name: nutritionForm.name.trim(),
      model_type: nutritionForm.model_type,
      description: nutritionForm.description.trim(),
      api_key: nutritionForm.api_key.trim(),
      keep_existing_key: nutritionForm.api_key.trim() === '',
      base_url: nutritionForm.base_url.trim(),
      provider: normalizedProvider,
      status: nutritionForm.status,
      is_nutrition_llm: true,
      base_backbone: nutritionForm.base_backbone.trim(),
      nutrition_tasks: nutritionForm.nutrition_tasks.trim(),
      source_ref: nutritionForm.source_ref.trim(),
    })
    notice.value = `已更新营养领域 LLM「${nutritionForm.name.trim()}」的配置信息。`
    nutritionEditOpen.value = false
    nutritionEditTarget.value = null
    await load()
  } catch (cause) {
    formError.value = cause instanceof Error ? cause.message : '保存营养领域模型配置失败'
  } finally {
    busy.value = false
  }
}

function openCreate(): void {
  dialogMode.value = 'create'
  editingId.value = null
  formError.value = ''
  nutritionCreateOpen.value = false
  nutritionEditOpen.value = false
  form.name = ''
  form.model_type = ''
  form.description = ''
  form.api_key = ''
  form.base_url = ''
  form.provider = ''
  form.status = 'available'
  form.has_existing_key = false
  form.existing_key_masked = ''
  dialogOpen.value = true
}

function openEdit(item: ModelCenterItem): void {
  if (isNutritionDomain(item)) {
    openNutritionEdit(item)
    return
  }
  dialogMode.value = 'edit'
  editingId.value = item.id
  formError.value = ''
  nutritionCreateOpen.value = false
  nutritionEditOpen.value = false
  form.name = item.name
  form.model_type = item.model_type
  form.description = item.description
  form.api_key = ''
  form.base_url = item.base_url
  form.provider = item.provider
  form.status = item.status
  form.has_existing_key = item.has_api_key
  form.existing_key_masked = item.api_key_masked
  dialogOpen.value = true
}

function onTypeChange(): void {
  if (dialogMode.value === 'create') {
    if (form.model_type === 'api') {
      if (!form.base_url || form.base_url.includes('11434')) form.base_url = 'https://api.openai.com/v1'
      if (!form.provider || form.provider.includes('本地')) form.provider = 'openai'
    } else if (form.model_type === 'local') {
      if (!form.base_url || form.base_url.startsWith('https://')) form.base_url = 'http://127.0.0.1:11434'
      if (!form.provider || form.provider === 'openai') form.provider = 'Ollama / 本地部署'
    }
  }
}

async function saveModel(): Promise<void> {
  formError.value = ''
  if (!form.name.trim()) { formError.value = '请输入模型名称'; return }
  if (form.model_type !== 'api' && form.model_type !== 'local') { formError.value = '请选择模型类型（API 模型或本地部署模型）'; return }
  busy.value = true
  try {
    if (dialogMode.value === 'create') {
      await api.createModel({
        name: form.name.trim(),
        model_type: form.model_type,
        description: form.description.trim(),
        api_key: form.api_key.trim(),
        base_url: form.base_url.trim(),
        provider: form.provider.trim(),
        status: form.status,
        is_nutrition_llm: false,
      })
      notice.value = `已添加模型「${form.name.trim()}」，可在个性化营养食谱问答与食谱定制中直接选用。`
    } else if (editingId.value != null) {
      await api.updateModel({
        id: editingId.value,
        name: form.name.trim(),
        model_type: form.model_type,
        description: form.description.trim(),
        api_key: form.api_key.trim(),
        keep_existing_key: form.api_key.trim() === '',
        base_url: form.base_url.trim(),
        provider: form.provider.trim(),
        status: form.status,
        is_nutrition_llm: false,
      })
      notice.value = `已保存模型「${form.name.trim()}」的配置。`
    }
    dialogOpen.value = false
    await load()
  } catch (cause) {
    formError.value = cause instanceof Error ? cause.message : '保存失败'
  } finally {
    busy.value = false
  }
}

async function confirmDelete(): Promise<void> {
  if (!deleteTarget.value || busy.value) return
  busy.value = true
  const removed = deleteTarget.value.name
  try {
    data.value = await api.deleteModel(deleteTarget.value.id)
    deleteTarget.value = null
    notice.value = `已删除模型「${removed}」。`
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '删除失败'
    deleteTarget.value = null
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="mc-page">
    <header class="mc-header">
      <div>
        <p class="mc-eyebrow">NUTRITION LLM MODEL CENTER</p>
        <h2>营养大模型中心</h2>
        <p>统一接入和管理营养领域专用 LLM、云端 API 模型与本地通用部署模型，为个性化食谱推荐与问答提供推理支撑。</p>
      </div>
      <div class="mc-header-actions">
        <input
          v-model="search"
          class="mc-search"
          placeholder="搜索模型（Food / Nutrition / DeepSeek）"
          aria-label="筛选模型"
        >
        <button class="mc-secondary" type="button" @click="emit('open-qa')">前往个性化食谱问答 ↗</button>
        <button class="mc-secondary" type="button" @click="openCreate">＋ 添加通用模型</button>
        <button class="mc-primary" type="button" @click="openNutritionCreate">＋ 添加营养 LLM</button>
      </div>
    </header>

    <div v-if="data" class="mc-stats">
      <article>
        <span>模型总数</span>
        <strong>{{ data.summary.total }}</strong>
        <small>当前可用 {{ data.summary.available_count }} 个，实时同步至问答</small>
      </article>
      <article class="mc-stat-highlight">
        <span>营养领域 LLM</span>
        <strong>{{ nutritionDomainCount }}</strong>
        <small>支持专用添加与配置编辑双界面</small>
      </article>
      <article>
        <span>云端 API 模型</span>
        <strong>{{ data.summary.api_count }}</strong>
        <small>兼容 OpenAI 接口协议</small>
      </article>
      <article>
        <span>通用本地模型</span>
        <strong>{{ generalLocalCount }}</strong>
        <small>面向 Ollama / vLLM 私有化节点</small>
      </article>
    </div>

    <p v-if="error" class="mc-alert mc-alert-error" role="alert">{{ error }}</p>
    <p v-if="notice" class="mc-alert mc-alert-ok" role="status">{{ notice }}</p>

    <div v-if="loading" class="mc-loading">正在加载营养大模型中心配置…</div>
    <template v-else-if="data">
      <!-- 分组 1：营养领域专用 LLM -->
      <section class="mc-group mc-group-domain-wrap">
        <div class="mc-group-head mc-group-nutrition">
          <div class="mc-group-title-row">
            <strong>营养领域 LLM</strong>
            <span class="mc-badge">{{ filteredNutrition.length }}</span>
            <small>面向食品与营养领域微调的专用大语言模型，支持基座、营养任务与论文/仓库来源管理</small>
          </div>
          <button class="mc-head-cta" type="button" @click="openNutritionCreate">＋ 新增营养 LLM</button>
        </div>
        <div class="mc-grid mc-grid-nutrition">
          <article
            v-for="item in filteredNutrition"
            :key="item.id"
            class="mc-card domain"
            :class="{ disabled: item.status !== 'available' }"
          >
            <div class="mc-card-top">
              <div class="mc-card-title">
                <i class="mc-dot" :class="item.status"></i>
                <strong>{{ item.name }}</strong>
              </div>
              <div class="mc-card-ops">
                <button class="mc-icon-btn edit" type="button" title="编辑营养 LLM 配置" @click="openNutritionEdit(item)">✎</button>
                <button class="mc-icon-btn del" type="button" title="删除模型" @click="deleteTarget = item">🗑</button>
              </div>
            </div>
            <p class="mc-card-desc">{{ item.description || '营养与食品领域专用大语言模型' }}</p>
            <div v-if="parseTasks(item.nutrition_tasks).length" class="mc-task-tags">
              <span v-for="t in parseTasks(item.nutrition_tasks)" :key="t">{{ t }}</span>
            </div>
            <div class="mc-card-meta">
              <span class="mc-domain-tag">{{ item.provider || '营养领域' }}</span>
              <span v-if="item.base_backbone" class="mc-backbone-tag">{{ item.base_backbone }}</span>
              <em :class="{ off: item.status !== 'available' }">{{ item.status === 'available' ? '可用' : '停用' }}</em>
              <a
                v-if="item.source_ref && isHttpUrl(item.source_ref)"
                class="mc-ref-link"
                :href="item.source_ref"
                target="_blank"
                rel="noopener noreferrer"
              >模型来源 ↗</a>
            </div>
          </article>
          <p v-if="!filteredNutrition.length" class="mc-empty">暂无匹配的营养领域 LLM，可点击右上角“＋ 添加营养 LLM”接入新模型。</p>
        </div>
      </section>

      <!-- 分组 2：云端 API 模型 -->
      <section class="mc-group">
        <div class="mc-group-head mc-group-api">
          <div class="mc-group-title-row">
            <strong>API 模型</strong>
            <span class="mc-badge">{{ filteredApi.length }}</span>
          </div>
          <small>支持通过兼容 OpenAI 的 API 接口调用云端大模型</small>
        </div>
        <div class="mc-grid">
          <article v-for="item in filteredApi" :key="item.id" class="mc-card" :class="{ disabled: item.status !== 'available' }">
            <div class="mc-card-top">
              <div class="mc-card-title">
                <i class="mc-dot" :class="item.status"></i>
                <strong>{{ item.name }}</strong>
              </div>
              <div class="mc-card-ops">
                <button class="mc-icon-btn edit" type="button" title="编辑模型配置" @click="openEdit(item)">✎</button>
                <button class="mc-icon-btn del" type="button" title="删除模型" @click="deleteTarget = item">🗑</button>
              </div>
            </div>
            <p class="mc-card-desc">{{ item.description || '外部 API 接入模型' }}</p>
            <div class="mc-card-meta">
              <span>{{ item.provider || 'API' }}</span>
              <em :class="{ configured: item.has_api_key }">{{ item.has_api_key ? '已配 Key' : '未配 Key' }}</em>
              <em :class="{ off: item.status !== 'available' }">{{ item.status === 'available' ? '可用' : '停用' }}</em>
            </div>
          </article>
          <p v-if="!filteredApi.length" class="mc-empty">暂无匹配的 API 模型。</p>
        </div>
      </section>

      <!-- 分组 3：通用本地部署模型 -->
      <section class="mc-group">
        <div class="mc-group-head mc-group-local">
          <div class="mc-group-title-row">
            <strong>本地通用部署模型</strong>
            <span class="mc-badge">{{ filteredGeneralLocal.length }}</span>
          </div>
          <small>面向本地私有化推理节点（Ollama / vLLM）部署的开源通用大语言模型</small>
        </div>
        <div class="mc-grid">
          <article v-for="item in filteredGeneralLocal" :key="item.id" class="mc-card" :class="{ disabled: item.status !== 'available' }">
            <div class="mc-card-top">
              <div class="mc-card-title">
                <i class="mc-dot" :class="item.status"></i>
                <strong>{{ item.name }}</strong>
              </div>
              <div class="mc-card-ops">
                <button class="mc-icon-btn edit" type="button" title="编辑模型配置" @click="openEdit(item)">✎</button>
                <button class="mc-icon-btn del" type="button" title="删除模型" @click="deleteTarget = item">🗑</button>
              </div>
            </div>
            <p class="mc-card-desc">{{ item.description || '本地部署大语言模型' }}</p>
            <div class="mc-card-meta">
              <span>{{ item.provider || '本地部署' }}</span>
              <em :class="{ off: item.status !== 'available' }">{{ item.status === 'available' ? '可用' : '停用' }}</em>
            </div>
          </article>
          <p v-if="!filteredGeneralLocal.length" class="mc-empty">暂无匹配的本地通用部署模型。</p>
        </div>
      </section>
    </template>

    <!-- ==================== 界面 1：添加营养领域 LLM ==================== -->
    <div v-if="nutritionCreateOpen" class="mc-backdrop" @click.self="nutritionCreateOpen = false">
      <section class="mc-modal mc-modal-wide" role="dialog" aria-modal="true" aria-labelledby="mc-nutri-create-title">
        <div class="mc-modal-head mc-modal-head-nutri">
          <div>
            <span class="mc-modal-eyebrow">营养领域 LLM · 新增接入界面</span>
            <h3 id="mc-nutri-create-title">添加营养领域 LLM</h3>
          </div>
          <button type="button" aria-label="关闭" @click="nutritionCreateOpen = false">×</button>
        </div>
        <div class="mc-modal-body">
          <p class="mc-modal-lead">登记食品与营养领域微调大语言模型，配置基座架构、擅长营养任务、服务接口及开源/论文出处，保存后自动归入“营养领域 LLM”专区。</p>
          <div class="mc-row-2">
            <label>
              <span class="mc-label-title">营养模型名称 <b>*</b></span>
              <input v-model="nutritionForm.name" maxlength="100" placeholder="例如 NutriChat-8B / FoodGPT-7B">
            </label>
            <label>
              <span class="mc-label-title">接入部署方式 <b>*</b></span>
              <select v-model="nutritionForm.model_type" @change="onNutritionTypeChange">
                <option value="local">本地部署推理（Ollama / vLLM）</option>
                <option value="api">云端 API 接口（OpenAI 兼容）</option>
              </select>
            </label>
          </div>
          <div class="mc-row-2">
            <label>
              基座模型与微调方式
              <input v-model="nutritionForm.base_backbone" maxlength="120" placeholder="例如 Llama-3-8B LoRA / Qwen2.5-7B">
            </label>
            <label>
              来源机构 / 标签
              <input v-model="nutritionForm.provider" maxlength="80" placeholder="例如 营养领域 · HuggingFace / ACL 2025">
            </label>
          </div>
          <div class="mc-field-group">
            <span class="mc-field-label">擅长营养任务（点击快速勾选，支持自定义补充）</span>
            <div class="mc-chip-picker">
              <button
                v-for="task in NUTRITION_TASK_PRESETS"
                :key="task"
                type="button"
                class="mc-chip"
                :class="{ active: hasNutritionTask(task) }"
                @click="toggleNutritionTask(task)"
              >{{ hasNutritionTask(task) ? '✓ ' : '+ ' }}{{ task }}</button>
            </div>
            <input v-model="nutritionForm.nutrition_tasks" maxlength="240" placeholder="多个任务用逗号分隔，如：营养估算, 健康评级, 膳食推荐">
          </div>
          <div class="mc-row-2">
            <label>
              {{ nutritionForm.model_type === 'local' ? '本地推理服务地址（Base URL）' : '云端 API 地址（Base URL）' }}
              <input v-model="nutritionForm.base_url" maxlength="300" :placeholder="nutritionForm.model_type === 'local' ? 'http://127.0.0.1:11434' : 'https://api.example.com/v1'">
            </label>
            <label>
              模型来源 / 论文或仓库链接
              <input v-model="nutritionForm.source_ref" maxlength="300" placeholder="https://huggingface.co/... 或 https://arxiv.org/abs/...">
            </label>
          </div>
          <div :class="nutritionForm.model_type === 'api' ? 'mc-row-2' : ''">
            <label v-if="nutritionForm.model_type === 'api'">
              <span class="mc-label-title">API Key</span>
              <input v-model="nutritionForm.api_key" type="password" autocomplete="off" placeholder="请输入 API Key（如 sk-...）">
            </label>
            <label>
              <span class="mc-label-title">初始启用状态</span>
              <select v-model="nutritionForm.status">
                <option value="available">可用（同步至问答）</option>
                <option value="disabled">停用（暂不开放）</option>
              </select>
            </label>
          </div>
          <label>
            模型功能与语料说明
            <textarea v-model="nutritionForm.description" rows="2" maxlength="500" placeholder="说明该营养 LLM 的训练数据、适用场景与特点"></textarea>
          </label>
          <p v-if="formError" class="mc-alert mc-alert-error" role="alert">{{ formError }}</p>
        </div>
        <div class="mc-modal-actions">
          <button class="mc-secondary" type="button" @click="nutritionCreateOpen = false">取消</button>
          <button class="mc-primary" type="button" :disabled="busy" @click="submitNutritionCreate">{{ busy ? '添加中…' : '确认添加营养 LLM' }}</button>
        </div>
      </section>
    </div>

    <!-- ==================== 界面 2：编辑营养领域 LLM 配置 ==================== -->
    <div v-if="nutritionEditOpen && nutritionEditTarget" class="mc-backdrop" @click.self="nutritionEditOpen = false">
      <section class="mc-modal mc-modal-wide" role="dialog" aria-modal="true" aria-labelledby="mc-nutri-edit-title">
        <div class="mc-modal-head mc-modal-head-edit">
          <div>
            <span class="mc-modal-eyebrow">营养领域 LLM · 配置编辑界面</span>
            <h3 id="mc-nutri-edit-title">编辑营养领域 LLM 配置</h3>
          </div>
          <button type="button" aria-label="关闭" @click="nutritionEditOpen = false">×</button>
        </div>
        <div class="mc-modal-body">
          <div class="mc-edit-summary">
            <div>
              <strong>{{ nutritionEditTarget.name }}</strong>
              <span>当前接入：{{ nutritionEditTarget.model_type === 'local' ? '本地推理节点' : '云端 API 接口' }} · 更新于 {{ nutritionEditTarget.updated_at.replace('T', ' ').slice(0, 19) }}</span>
            </div>
            <div class="mc-edit-summary-right">
              <em :class="{ off: nutritionForm.status !== 'available' }">{{ nutritionForm.status === 'available' ? '运行可用' : '已停用' }}</em>
              <a
                v-if="nutritionForm.source_ref && isHttpUrl(nutritionForm.source_ref)"
                :href="nutritionForm.source_ref"
                target="_blank"
                rel="noopener noreferrer"
              >查看模型主页 ↗</a>
            </div>
          </div>
          <div class="mc-row-2">
            <label>
              <span class="mc-label-title">营养模型名称 <b>*</b></span>
              <input v-model="nutritionForm.name" maxlength="100">
            </label>
            <label>
              <span class="mc-label-title">接入部署方式 <b>*</b></span>
              <select v-model="nutritionForm.model_type" @change="onNutritionTypeChange">
                <option value="local">本地部署推理（Ollama / vLLM）</option>
                <option value="api">云端 API 接口（OpenAI 兼容）</option>
              </select>
            </label>
          </div>
          <div class="mc-row-2">
            <label>
              基座模型与微调方式
              <input v-model="nutritionForm.base_backbone" maxlength="120" placeholder="例如 Llama-3-8B LoRA">
            </label>
            <label>
              来源机构 / 标签
              <input v-model="nutritionForm.provider" maxlength="80" placeholder="例如 营养领域 · HuggingFace">
            </label>
          </div>
          <div class="mc-field-group">
            <span class="mc-field-label">擅长营养任务</span>
            <div class="mc-chip-picker">
              <button
                v-for="task in NUTRITION_TASK_PRESETS"
                :key="task"
                type="button"
                class="mc-chip"
                :class="{ active: hasNutritionTask(task) }"
                @click="toggleNutritionTask(task)"
              >{{ hasNutritionTask(task) ? '✓ ' : '+ ' }}{{ task }}</button>
            </div>
            <input v-model="nutritionForm.nutrition_tasks" maxlength="240">
          </div>
          <div class="mc-row-2">
            <label>
              {{ nutritionForm.model_type === 'local' ? '本地推理服务地址（Base URL）' : '云端 API 地址（Base URL）' }}
              <input v-model="nutritionForm.base_url" maxlength="300">
            </label>
            <label>
              模型来源 / 论文或仓库链接
              <input v-model="nutritionForm.source_ref" maxlength="300" placeholder="https://huggingface.co/...">
            </label>
          </div>
          <div :class="nutritionForm.model_type === 'api' ? 'mc-row-2' : ''">
            <label v-if="nutritionForm.model_type === 'api'">
              <span class="mc-label-title">API Key</span>
              <input
                v-model="nutritionForm.api_key"
                type="password"
                autocomplete="off"
                :placeholder="nutritionForm.has_existing_key ? '已保存（' + nutritionForm.existing_key_masked + '），留空保持不变' : '请输入 API Key（如 sk-...）'"
              >
            </label>
            <label>
              <span class="mc-label-title">运行状态</span>
              <select v-model="nutritionForm.status">
                <option value="available">可用（同步至问答）</option>
                <option value="disabled">停用（暂不开放）</option>
              </select>
            </label>
          </div>
          <label>
            模型功能与语料说明
            <textarea v-model="nutritionForm.description" rows="2" maxlength="500"></textarea>
          </label>
          <p v-if="formError" class="mc-alert mc-alert-error" role="alert">{{ formError }}</p>
        </div>
        <div class="mc-modal-actions">
          <button class="mc-secondary" type="button" @click="nutritionEditOpen = false">取消</button>
          <button class="mc-primary" type="button" :disabled="busy" @click="submitNutritionEdit">{{ busy ? '保存中…' : '保存营养 LLM 配置' }}</button>
        </div>
      </section>
    </div>

    <!-- 通用 API / 本地模型添加与编辑弹窗 -->
    <div v-if="dialogOpen" class="mc-backdrop" @click.self="dialogOpen = false">
      <section class="mc-modal" role="dialog" aria-modal="true" aria-labelledby="mc-modal-title">
        <div class="mc-modal-head">
          <h3 id="mc-modal-title">{{ dialogMode === 'create' ? '添加通用模型' : '编辑模型配置' }}</h3>
          <button type="button" aria-label="关闭" @click="dialogOpen = false">×</button>
        </div>
        <div class="mc-modal-body">
          <div class="mc-row-2">
            <label>
              <span class="mc-label-title">模型名称 <b>*</b></span>
              <input v-model="form.name" maxlength="100" placeholder="请输入模型名称，如 gpt-4-turbo">
            </label>
            <label>
              <span class="mc-label-title">模型类型 <b>*</b></span>
              <select v-model="form.model_type" @change="onTypeChange">
                <option value="api">API 模型</option>
                <option value="local">本地部署模型</option>
              </select>
            </label>
          </div>
          <label>
            模型描述
            <textarea v-model="form.description" rows="2" maxlength="500" placeholder="请输入模型描述"></textarea>
          </label>
          <template v-if="form.model_type === 'api'">
            <div class="mc-row-2">
              <label>
                API Key
                <input v-model="form.api_key" type="password" autocomplete="off" :placeholder="form.has_existing_key ? '已保存（' + form.existing_key_masked + '），留空保持不变' : '请输入 API Key（如 sk-...）'">
              </label>
              <label>
                Base URL
                <input v-model="form.base_url" placeholder="例如 https://api.openai.com/v1">
              </label>
            </div>
            <label>
              API 提供商
              <input v-model="form.provider" placeholder="例如 openai / zhipu / deepseek / google">
            </label>
          </template>
          <template v-else-if="form.model_type === 'local'">
            <div class="mc-row-2">
              <label>
                本地服务地址（Base URL）
                <input v-model="form.base_url" placeholder="例如 http://127.0.0.1:11434">
              </label>
              <label>
                推理引擎 / 提供商
                <input v-model="form.provider" placeholder="例如 Ollama / vLLM / 本地部署">
              </label>
            </div>
          </template>
          <label>
            <span class="mc-label-title">模型状态</span>
            <select v-model="form.status">
              <option value="available">可用</option>
              <option value="disabled">停用</option>
            </select>
          </label>
          <p v-if="formError" class="mc-alert mc-alert-error" role="alert">{{ formError }}</p>
        </div>
        <div class="mc-modal-actions">
          <button class="mc-secondary" type="button" @click="dialogOpen = false">取消</button>
          <button class="mc-primary" type="button" :disabled="busy" @click="saveModel">{{ busy ? '保存中…' : '保存模型' }}</button>
        </div>
      </section>
    </div>

    <!-- 删除确认弹窗 -->
    <div v-if="deleteTarget" class="mc-backdrop" @click.self="deleteTarget = null">
      <section class="mc-modal mc-confirm" role="dialog" aria-modal="true">
        <div class="mc-modal-head">
          <h3>删除模型配置？</h3>
          <button type="button" aria-label="关闭" @click="deleteTarget = null">×</button>
        </div>
        <div class="mc-modal-body">
          <p>确认从营养大模型中心移除 <strong>{{ deleteTarget.name }}</strong>（{{ isNutritionDomain(deleteTarget) ? '营养领域 LLM' : (deleteTarget.model_type === 'api' ? 'API 模型' : '本地部署模型') }}）？删除后问答界面将不再展示该模型。</p>
        </div>
        <div class="mc-modal-actions">
          <button class="mc-secondary" type="button" @click="deleteTarget = null">取消</button>
          <button class="mc-danger" type="button" :disabled="busy" @click="confirmDelete">{{ busy ? '删除中…' : '确认删除' }}</button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.mc-page{display:grid;gap:18px}
.mc-header{display:flex;justify-content:space-between;align-items:flex-end;gap:18px;flex-wrap:wrap}
.mc-eyebrow{margin:0;font-size:11px;font-weight:800;letter-spacing:.16em;color:#493a32}
.mc-header h2{margin:6px 0 6px;font-size:26px;color:#493a32}
.mc-header p{margin:0;color:#78675b;font-size:14px}
.mc-header-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.mc-search{min-width:290px;padding:9px 12px;border:1px solid #eadccd;border-radius:10px;background:#fff;color:#493a32;font-size:13px;outline:none}
.mc-search:focus{border-color:#493a32;box-shadow:0 0 0 3px #493a321a}
.mc-primary{border:0;border-radius:10px;background:#a65f46;color:#fff;padding:10px 18px;font-weight:700;font-size:13px;cursor:pointer}
.mc-primary:hover{background:#5b473c}
.mc-primary:disabled{opacity:.55;cursor:not-allowed}
.mc-secondary{border:1px solid #eadccd;border-radius:10px;background:#fff;color:#5b473c;padding:9px 15px;font-weight:700;font-size:13px;cursor:pointer}
.mc-secondary:hover{background:#fbf5ed}
.mc-danger{border:0;border-radius:10px;background:#c63e3e;color:#fff;padding:9px 16px;font-weight:700;font-size:13px;cursor:pointer}
.mc-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.mc-stats article{background:#fff;border:1px solid #eadccd;border-radius:14px;padding:16px 18px;display:grid;gap:4px}
.mc-stats article.mc-stat-highlight{border-color:#d9bfa9;background:linear-gradient(180deg,#fbf5ed,#ffffff 70%)}
.mc-stats span{font-size:12px;font-weight:700;color:#5b473c}
.mc-stats strong{font-size:28px;color:#493a32;line-height:1.15}
.mc-stats small{font-size:12px;color:#78675b}
.mc-alert{margin:0;padding:11px 14px;border-radius:10px;font-size:13px}
.mc-alert-error{background:#fdeeee;color:#a53030;border:1px solid #f4c7c7}
.mc-alert-ok{background:#fbf5ed;color:#5b473c;border:1px solid #d9bfa9}
.mc-loading{padding:36px;text-align:center;color:#78675b;background:#fff;border:1px solid #eadccd;border-radius:14px}
.mc-group{background:#fff;border:1px solid #eadccd;border-radius:16px;overflow:hidden;box-shadow:0 8px 24px #493a320a}
.mc-group-domain-wrap{border-color:#d9bfa9}
.mc-group-head{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 20px;color:#493a32;flex-wrap:wrap}
.mc-group-title-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.mc-group-nutrition{background:linear-gradient(90deg,#f2dfcd,#f9eee3)}
.mc-group-api{background:linear-gradient(90deg,#e6ebdf,#f3f5ed)}
.mc-group-local{background:linear-gradient(90deg,#eee3d7,#faf3eb)}
.mc-group-head strong{font-size:15px}
.mc-group-head small{font-size:12px;color:#675449;opacity:1}
.mc-head-cta{border:1px solid #d9bfa9;border-radius:8px;background:#ffffff80;color:#493a32;padding:6px 13px;font-size:12px;font-weight:700;cursor:pointer}
.mc-head-cta:hover{background:#ffffff33}
.mc-badge{display:inline-flex;align-items:center;justify-content:center;min-width:24px;height:22px;padding:0 8px;border-radius:999px;background:#ffffff30;font-size:12px;font-weight:800}
.mc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;padding:18px}
.mc-grid-nutrition{grid-template-columns:repeat(auto-fill,minmax(285px,1fr))}
.mc-card{border:1px solid #eadccd;border-radius:12px;padding:13px 14px;background:#fffaf4;display:grid;gap:8px;transition:border-color .15s,box-shadow .15s;align-content:start}
.mc-card:hover{border-color:#d9bfa9;box-shadow:0 6px 18px #493a3214}
.mc-card.domain{border-color:#d9bfa9;background:linear-gradient(180deg,#fffaf4,#ffffff 48%)}
.mc-card.disabled{opacity:.6;background:#fffaf4}
.mc-card-top{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.mc-card-title{display:flex;align-items:center;gap:7px;min-width:0}
.mc-card-title strong{font-size:14px;color:#493a32;word-break:break-word}
.mc-dot{width:8px;height:8px;border-radius:50%;flex:none;background:#1688c0}
.mc-dot.disabled{background:#9aa8b3}
.mc-card-ops{display:flex;gap:5px;flex:none}
.mc-icon-btn{width:26px;height:26px;border-radius:7px;border:1px solid transparent;display:grid;place-items:center;font-size:12px;cursor:pointer}
.mc-icon-btn.edit{background:#fbf5ed;color:#493a32;border-color:#eadccd}
.mc-icon-btn.edit:hover{background:#eadccd}
.mc-icon-btn.del{background:#fcecec;color:#c24040;border-color:#f5d0d0}
.mc-icon-btn.del:hover{background:#f8d9d9}
.mc-card-desc{margin:0;font-size:12px;color:#78675b;line-height:1.5;min-height:36px}
.mc-task-tags{display:flex;flex-wrap:wrap;gap:5px}
.mc-task-tags span{font-size:11px;padding:2px 7px;border-radius:6px;background:#fbf5ed;color:#5b473c;border:1px solid #eadccd;font-weight:600}
.mc-card-meta{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:11px}
.mc-card-meta span{padding:2px 8px;border-radius:999px;background:#fbf5ed;color:#5b473c;font-weight:700}
.mc-card-meta span.mc-domain-tag{background:#a65f46;color:#ffffff}
.mc-card-meta span.mc-backbone-tag{background:#fbf5ed;color:#5b473c;font-weight:600}
.mc-card-meta em{font-style:normal;padding:2px 8px;border-radius:999px;background:#fbf5ed;color:#5b473c;font-weight:600}
.mc-card-meta em.configured{background:#fbf5ed;color:#5b473c}
.mc-card-meta em.off{background:#f1ecec;color:#8c5a5a}
.mc-ref-link{margin-left:auto;font-size:11px;font-weight:700;color:#493a32;text-decoration:none}
.mc-ref-link:hover{text-decoration:underline}
.mc-empty{grid-column:1/-1;margin:8px 0;text-align:center;color:#78675b;font-size:13px}
.mc-backdrop{position:fixed;inset:0;z-index:1000;background:#a65f4666;display:grid;place-items:center;padding:20px;overflow-y:auto}
.mc-modal{width:min(620px,100%);background:#fff;border-radius:16px;box-shadow:0 24px 60px #493a3238;overflow:hidden}
.mc-modal-wide{width:min(720px,100%)}
.mc-confirm{width:min(440px,100%)}
.mc-modal-head{display:flex;justify-content:space-between;align-items:center;padding:16px 22px;border-bottom:1px solid #fbf5ed}
.mc-modal-head-nutri{background:linear-gradient(90deg,#fffaf4,#ffffff 75%);border-bottom-color:#eadccd}
.mc-modal-head-edit{background:linear-gradient(90deg,#fbf5ed,#ffffff 75%);border-bottom-color:#eadccd}
.mc-modal-eyebrow{display:inline-block;font-size:11px;font-weight:800;letter-spacing:.08em;color:#493a32;margin-bottom:2px}
.mc-modal-head h3{margin:0;font-size:18px;color:#493a32}
.mc-modal-head button{border:0;background:transparent;font-size:24px;color:#78675b;cursor:pointer;line-height:1}
.mc-modal-lead{margin:0;font-size:12.5px;color:#5b473c;line-height:1.55;background:#fffaf4;border:1px solid #eadccd;border-radius:10px;padding:9px 12px}
.mc-edit-summary{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:11px 14px;border-radius:10px;background:#fffaf4;border:1px solid #eadccd}
.mc-edit-summary strong{display:block;font-size:14px;color:#493a32}
.mc-edit-summary span{display:block;font-size:12px;color:#5b473c;margin-top:2px}
.mc-edit-summary-right{display:flex;align-items:center;gap:10px;font-size:12px}
.mc-edit-summary-right em{font-style:normal;padding:3px 9px;border-radius:999px;background:#fbf5ed;color:#5b473c;font-weight:700}
.mc-edit-summary-right em.off{background:#f3e8e8;color:#994747}
.mc-edit-summary-right a{color:#493a32;font-weight:700;text-decoration:none}
.mc-edit-summary-right a:hover{text-decoration:underline}
.mc-modal-body{padding:18px 22px;display:grid;gap:12px}
.mc-modal-body label,.mc-field-group{display:grid;gap:6px;font-size:13px;font-weight:700;color:#493a32}
.mc-label-title{display:inline-flex;align-items:center;gap:4px}
.mc-field-label{font-size:13px;font-weight:700;color:#493a32}
.mc-modal-body label b{color:#c73b3b}
.mc-modal-body input,.mc-modal-body select,.mc-modal-body textarea{width:100%;padding:9px 12px;border:1px solid #eadccd;border-radius:9px;font-size:13px;color:#493a32;background:#fff;font-weight:400;outline:none;box-sizing:border-box}
.mc-modal-body input:focus,.mc-modal-body select:focus,.mc-modal-body textarea:focus{border-color:#493a32;box-shadow:0 0 0 3px #493a321a}
.mc-chip-picker{display:flex;flex-wrap:wrap;gap:6px}
.mc-chip{border:1px solid #eadccd;border-radius:999px;background:#fffaf4;color:#5b473c;padding:4px 10px;font-size:12px;font-weight:600;cursor:pointer;transition:all .12s}
.mc-chip:hover{border-color:#8b796b;background:#fbf5ed}
.mc-chip.active{border-color:#493a32;background:#a65f46;color:#fff}
.mc-row-2{display:grid;grid-template-columns:1fr 1fr;gap:12px;align-items:start}
.mc-modal-actions{display:flex;justify-content:flex-end;gap:10px;padding:14px 22px;border-top:1px solid #fbf5ed;background:#fffaf4}
@media(max-width:780px){.mc-stats{grid-template-columns:repeat(2,1fr)}.mc-row-2{grid-template-columns:1fr}}
</style>

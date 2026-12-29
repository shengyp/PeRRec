<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../api'
import CardSelect, { type CardSelectOption } from './CardSelect.vue'
import type { FoodcomGraphStatistics, FoodcomGraphTriplePage, FoodcomSummary, KgSummary, KgTriple, KgTriplePage, KgValidationResult, ModelOption } from '../types'

const emit = defineEmits<{ (event: 'open-foodcom' | 'open-graph'): void }>()

type SubView = 'home' | 'upload' | 'stats'
const subView = ref<SubView>('home')

const summary = ref<KgSummary | null>(null)
const foodcom = ref<FoodcomSummary | null>(null)
const foodcomStats = ref<FoodcomGraphStatistics | null>(null)
const foodcomTriples = ref<FoodcomGraphTriplePage | null>(null)
const selectedDataset = ref<number | 'foodcom'>('foodcom')

const deleteDialog = ref(false)
const deleting = ref(false)
const datasetNotice = ref('')
const renameName = ref('')
const renaming = ref(false)

const triples = ref<KgTriplePage | null>(null)
const file = ref<File | null>(null)
const fileText = ref('')
const validation = ref<KgValidationResult | null>(null)
const validating = ref(false)
const name = ref('')
const source = ref('')
const useLlmConfidence = ref(true)
const confidenceModels = ref<ModelOption[]>([])
const selectedModelId = ref('')

const search = ref('')
const filterRelation = ref('')
const filterMinConf = ref<string>('')
const page = ref(1)
const busy = ref(false)
const loading = ref(true)
const error = ref('')
const success = ref('')

// Single quadruple CRUD dialog & batch/single delete confirmation
const tripleDialog = ref(false)
const tripleMode = ref<'create' | 'edit'>('create')
const editingTripleId = ref<number | null>(null)
const tripleSaving = ref(false)
const tripleError = ref('')
const selectedTripleIds = ref<number[]>([])
const tripleDeleteDialog = ref(false)
const tripleDeleteTargets = ref<KgTriple[]>([])
const tripleDeleting = ref(false)
const manageSearch = ref('')
const tripleForm = reactive({
  head: '',
  head_type: '食材',
  relation: '推荐搭配',
  tail: '',
  tail_type: '食材',
  confidence: 0.85,
  source: '用户营养知识整理',
  evidence: '',
})

const selectedKgDataset = computed(() => selectedDataset.value === 'foodcom' ? null : summary.value?.datasets.find(item => item.id === selectedDataset.value) ?? null)
const datasetSelectorOptions = computed<CardSelectOption[]>(() => {
  const out: CardSelectOption[] = []
  if (foodcom.value?.available) out.push({ value: 'foodcom', label: '中文菜谱（只读）', badge: '默认索引' })
  for (const ds of summary.value?.datasets ?? []) {
    out.push({ value: ds.id, label: ds.name, badge: `${ds.triple_count} 条`, meta: ds.filename, sub: ds.source })
  }
  return out
})
const selectedId = computed(() => selectedDataset.value === 'foodcom' ? 0 : selectedDataset.value)
const bins = computed(() => summary.value?.confidence_bins ?? [])
const maxBin = computed(() => Math.max(1, ...bins.value.map(item => item.count)))
const maxFoodBin = computed(() => Math.max(1, ...(foodcomStats.value?.frequency_bins ?? []).map(item => item.count)))
const maxTopDegree = computed(() => Math.max(1, ...(summary.value?.top_entities ?? []).map(item => item.degree)))
const totalPages = computed(() => Math.max(1, Math.ceil(((selectedDataset.value === 'foodcom' ? foodcomTriples.value : triples.value)?.total ?? 0) / 20)))
const currentTripleItems = computed(() => triples.value?.items ?? [])
const allCurrentSelected = computed(() =>
  currentTripleItems.value.length > 0 && currentTripleItems.value.every(item => selectedTripleIds.value.includes(item.id)),
)

function toggleSelectAllTriples(checked: boolean): void {
  if (checked) {
    selectedTripleIds.value = currentTripleItems.value.map(item => item.id)
  } else {
    selectedTripleIds.value = []
  }
}

function toggleSelectTriple(id: number, checked: boolean): void {
  if (checked) {
    if (!selectedTripleIds.value.includes(id)) selectedTripleIds.value = [...selectedTripleIds.value, id]
  } else {
    selectedTripleIds.value = selectedTripleIds.value.filter(x => x !== id)
  }
}

interface PreviewSubgraphNode {
  id: string
  label: string
  category: string
  isRecipe: boolean
  x: number
  y: number
}
interface PreviewSubgraphEdge {
  id: string
  source: PreviewSubgraphNode
  target: PreviewSubgraphNode
  relation: string
  confidence: number
  evidence: string
  mx: number
  my: number
}

const selectedPreviewNode = ref<string | null>(null)

const previewSubgraph = computed<{ nodes: PreviewSubgraphNode[]; edges: PreviewSubgraphEdge[] }>(() => {
  const rows = validation.value?.preview ?? []
  if (!rows.length) return { nodes: [], edges: [] }

  const nodeMap = new Map<string, { label: string; category: string; isRecipe: boolean; degree: number }>()
  for (const r of rows) {
    const h = nodeMap.get(r.head) ?? { label: r.head, category: r.head_type || '食材', isRecipe: r.head_type === '食谱' || r.relation === '包含食材', degree: 0 }
    h.degree += 1
    if (r.head_type === '食谱' || r.relation === '包含食材') h.isRecipe = true
    if (r.head_type && r.head_type !== '未分类') h.category = r.head_type
    nodeMap.set(r.head, h)

    const t = nodeMap.get(r.tail) ?? { label: r.tail, category: r.tail_type || '食材', isRecipe: r.tail_type === '食谱', degree: 0 }
    t.degree += 1
    if (r.tail_type && r.tail_type !== '未分类') t.category = r.tail_type
    nodeMap.set(r.tail, t)
  }

  const allNodes = Array.from(nodeMap.values())
  const recipeHubs = allNodes.filter(n => n.isRecipe).sort((a, b) => b.degree - a.degree)
  const hubs = recipeHubs.length
    ? recipeHubs
    : [...allNodes].sort((a, b) => b.degree - a.degree).slice(0, Math.min(2, allNodes.length))
  const hubSet = new Set(hubs.map(h => h.label))
  const pos = new Map<string, { x: number; y: number }>()

  const W = 980
  const H = 390
  if (hubs.length === 1) {
    pos.set(hubs[0].label, { x: W / 2, y: H / 2 })
    const others = allNodes.filter(n => !hubSet.has(n.label))
    others.forEach((n, idx) => {
      const ang = -Math.PI / 2 + (2 * Math.PI * idx) / Math.max(1, others.length)
      pos.set(n.label, {
        x: Math.round(W / 2 + Math.cos(ang) * 320),
        y: Math.round(H / 2 + Math.sin(ang) * 145),
      })
    })
  } else if (hubs.length === 2) {
    const leftHub = hubs[0].label
    const rightHub = hubs[1].label
    pos.set(leftHub, { x: 245, y: 195 })
    pos.set(rightHub, { x: 735, y: 195 })

    const leftKids: string[] = []
    const rightKids: string[] = []
    const extraKids: string[] = []
    for (const n of allNodes) {
      if (hubSet.has(n.label)) continue
      const toLeft = rows.some(r => (r.head === leftHub && r.tail === n.label) || (r.tail === leftHub && r.head === n.label))
      const toRight = rows.some(r => (r.head === rightHub && r.tail === n.label) || (r.tail === rightHub && r.head === n.label))
      if (toLeft && !toRight) leftKids.push(n.label)
      else if (toRight && !toLeft) rightKids.push(n.label)
      else extraKids.push(n.label)
    }

    const leftAngles = [-2.55, -1.78, -0.78, 0.55, 2.35, 1.45]
    leftKids.forEach((lbl, idx) => {
      const ang = leftAngles[idx % leftAngles.length]
      const rx = Math.cos(ang) > 0 ? 185 : 175
      const ry = 140
      pos.set(lbl, {
        x: Math.max(85, Math.min(445, Math.round(245 + Math.cos(ang) * rx))),
        y: Math.max(46, Math.min(344, Math.round(195 + Math.sin(ang) * ry))),
      })
    })

    const rightAngles = [-2.35, -1.32, -0.58, 0.72, 1.75, 2.55]
    rightKids.forEach((lbl, idx) => {
      const ang = rightAngles[idx % rightAngles.length]
      const rx = Math.cos(ang) < 0 ? 185 : 175
      const ry = 140
      pos.set(lbl, {
        x: Math.max(535, Math.min(895, Math.round(735 + Math.cos(ang) * rx))),
        y: Math.max(46, Math.min(344, Math.round(195 + Math.sin(ang) * ry))),
      })
    })

    extraKids.forEach((lbl, idx) => {
      pos.set(lbl, { x: 490, y: 70 + idx * 75 })
    })
  } else {
    allNodes.forEach((n, idx) => {
      const ang = -Math.PI / 2 + (2 * Math.PI * idx) / Math.max(1, allNodes.length)
      const rx = hubSet.has(n.label) ? 180 : 370
      const ry = hubSet.has(n.label) ? 85 : 150
      pos.set(n.label, {
        x: Math.round(W / 2 + Math.cos(ang) * rx),
        y: Math.round(H / 2 + Math.sin(ang) * ry),
      })
    })
  }

  const placedNodes: PreviewSubgraphNode[] = allNodes.map(n => {
    const p = pos.get(n.label) ?? { x: W / 2, y: H / 2 }
    return { id: n.label, label: n.label, category: n.category, isRecipe: n.isRecipe, x: p.x, y: p.y }
  })
  const byId = new Map(placedNodes.map(n => [n.id, n]))
  const placedEdges: PreviewSubgraphEdge[] = rows.map((r, idx) => {
    const s = byId.get(r.head)!
    const t = byId.get(r.tail)!
    return {
      id: `${idx}-${r.head}-${r.relation}-${r.tail}`,
      source: s,
      target: t,
      relation: r.relation,
      confidence: r.confidence,
      evidence: r.evidence || '',
      mx: Math.round((s.x + t.x) / 2),
      my: Math.round((s.y + t.y) / 2),
    }
  })
  return { nodes: placedNodes, edges: placedEdges }
})

const activePreviewEdges = computed(() => {
  if (!selectedPreviewNode.value) return previewSubgraph.value.edges.slice(0, 4)
  return previewSubgraph.value.edges.filter(
    e => e.source.id === selectedPreviewNode.value || e.target.id === selectedPreviewNode.value,
  )
})

function formatIngredientCategory(row: { head_type: string; tail_type: string }): string {
  if (source.value.trim()) return source.value.trim()
  if (row.tail_type && row.tail_type !== '未分类') return row.tail_type
  if (row.head_type && row.head_type !== '未分类') return row.head_type
  return '营养食材'
}

async function load(datasetId?: number): Promise<void> {
  summary.value = await api.kgSummary(datasetId)
  if (selectedDataset.value !== 'foodcom' && summary.value.dataset) {
    const minC = filterMinConf.value === '' ? undefined : Number(filterMinConf.value)
    triples.value = await api.kgTriples(summary.value.dataset.id, search.value, page.value, filterRelation.value, minC)
  } else {
    triples.value = null
  }
}

onMounted(async () => {
  api.models().then(catalog => {
    confidenceModels.value = catalog.models.filter(m => m.available)
    selectedModelId.value = catalog.default || confidenceModels.value[0]?.id || ''
  }).catch(() => undefined)
  try {
    const kg = await api.kgSummary()
    summary.value = kg
    foodcom.value = await api.foodcomSummary()
    if (kg.available && kg.dataset) {
      selectedDataset.value = kg.dataset.id
      renameName.value = kg.dataset.name
      triples.value = await api.kgTriples(kg.dataset.id, '', 1)
    }
    if (foodcom.value.available) {
      [foodcomStats.value, foodcomTriples.value] = await Promise.all([api.foodcomGraphStatistics(), api.foodcomGraphTriples('', 1)])
    }
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '数据集加载失败' }
  finally { loading.value = false }
})

async function revalidateCurrentFile(): Promise<void> {
  if (!file.value || !fileText.value) return
  validating.value = true
  error.value = ''
  try {
    validation.value = await api.kgValidate(file.value.name, fileText.value, useLlmConfidence.value, selectedModelId.value)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '格式检查失败'
  } finally {
    validating.value = false
  }
}

async function pick(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  file.value = input.files?.[0] ?? null
  validation.value = null
  fileText.value = ''
  error.value = ''
  success.value = ''
  if (!file.value) return
  if (!name.value.trim()) name.value = file.value.name.replace(/\.(csv|json)$/i, '')
  if (file.value.size > 20_000_000) { error.value = '文件不能超过 20 MB'; return }
  validating.value = true
  try {
    fileText.value = await file.value.text()
    validation.value = await api.kgValidate(file.value.name, fileText.value, useLlmConfidence.value, selectedModelId.value)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '格式检查失败'
  } finally {
    validating.value = false
  }
}

async function upload(): Promise<void> {
  error.value = ''
  success.value = ''
  datasetNotice.value = ''
  if (!file.value) { error.value = '请先选择 CSV 或 JSON 食谱三元组文件'; return }
  if (!name.value.trim()) { error.value = '请填写数据集名称'; return }
  if (validation.value && !validation.value.valid) { error.value = '格式检查未通过，请根据下方错误提示修正文件后再导入'; return }
  busy.value = true
  try {
    const content = fileText.value || await file.value.text()
    const result = await api.kgImport(
      file.value.name,
      content,
      name.value.trim(),
      source.value.trim(),
      useLlmConfidence.value,
      selectedModelId.value,
    )
    summary.value = result
    selectedDataset.value = result.dataset!.id
    renameName.value = result.dataset!.name
    page.value = 1
    search.value = ''
    filterRelation.value = ''
    filterMinConf.value = ''
    triples.value = await api.kgTriples(result.dataset!.id, '', 1)
    success.value = '食谱三元组校验通过并完成置信度评估，已导入 ' + result.dataset!.triple_count.toLocaleString() + ' 条记录。'
    file.value = null
    fileText.value = ''
    validation.value = null
    const input = document.getElementById('kg-file') as HTMLInputElement | null
    if (input) input.value = ''
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '上传失败' }
  finally { busy.value = false }
}

async function changeDataset(id: number | 'foodcom'): Promise<void> {
  selectedDataset.value = id
  error.value = ''
  datasetNotice.value = ''
  page.value = 1
  search.value = ''
  manageSearch.value = ''
  selectedTripleIds.value = []
  filterRelation.value = ''
  filterMinConf.value = ''
  if (id === 'foodcom') {
    triples.value = null
    renameName.value = ''
    if (foodcom.value?.available) foodcomTriples.value = await api.foodcomGraphTriples('', 1)
    return
  }
  try {
    await load(id)
    renameName.value = summary.value?.dataset?.name ?? ''
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '切换失败' }
}

async function saveName(): Promise<void> {
  if (selectedDataset.value === 'foodcom' || renaming.value) return
  if (!renameName.value.trim()) { error.value = '请填写数据集名称'; return }
  renaming.value = true
  error.value = ''
  success.value = ''
  try {
    summary.value = await api.kgRename(selectedDataset.value, renameName.value.trim())
    renameName.value = summary.value.dataset?.name ?? renameName.value
    success.value = '数据集已重命名为“' + renameName.value + '”。'
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '重命名失败' }
  finally { renaming.value = false }
}

async function deleteSelected(): Promise<void> {
  if (selectedDataset.value === 'foodcom' || deleting.value || !selectedKgDataset.value) return
  deleting.value = true
  error.value = ''
  const deletedName = selectedKgDataset.value.name
  try {
    summary.value = await api.kgDelete(selectedDataset.value)
    selectedDataset.value = summary.value.dataset ? summary.value.dataset.id : 'foodcom'
    renameName.value = summary.value.dataset?.name ?? ''
    page.value = 1
    search.value = ''
    if (selectedDataset.value !== 'foodcom') {
      triples.value = await api.kgTriples(selectedDataset.value, '', 1)
    } else {
      triples.value = null
    }
    deleteDialog.value = false
    datasetNotice.value = '已删除“' + deletedName + '”及其关联分析任务。中文菜谱默认数据未受影响。'
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '删除失败'; deleteDialog.value = false }
  finally { deleting.value = false }
}

function openCreateTriple(): void {
  if (selectedDataset.value === 'foodcom') {
    error.value = '中文菜谱为只读基础索引，请先选择一个已上传的用户营养知识数据集再新增四元组。'
    return
  }
  tripleMode.value = 'create'
  editingTripleId.value = null
  tripleError.value = ''
  tripleForm.head = ''
  tripleForm.head_type = '食材'
  tripleForm.relation = summary.value?.relation_types?.[0]?.name || '搭配示例'
  tripleForm.tail = ''
  tripleForm.tail_type = '食材'
  tripleForm.confidence = 0.85
  tripleForm.source = selectedKgDataset.value?.source || '用户录入'
  tripleForm.evidence = ''
  tripleDialog.value = true
}

function openEditTriple(item: KgTriple): void {
  tripleMode.value = 'edit'
  editingTripleId.value = item.id
  tripleError.value = ''
  tripleForm.head = item.head
  tripleForm.head_type = item.head_type
  tripleForm.relation = item.relation
  tripleForm.tail = item.tail
  tripleForm.tail_type = item.tail_type
  tripleForm.confidence = item.confidence ?? 0.8
  tripleForm.source = item.source
  tripleForm.evidence = item.evidence
  tripleDialog.value = true
}

async function saveTriple(): Promise<void> {
  tripleError.value = ''
  if (!tripleForm.head.trim() || !tripleForm.relation.trim() || !tripleForm.tail.trim()) {
    tripleError.value = '起始实体、关系和目标实体均不能为空'
    return
  }
  if (Number.isNaN(tripleForm.confidence) || tripleForm.confidence < 0 || tripleForm.confidence > 1) {
    tripleError.value = '置信度必须在 0 到 1 之间'
    return
  }
  tripleSaving.value = true
  try {
    if (tripleMode.value === 'create') {
      await api.kgCreateTriple({
        dataset_id: selectedId.value,
        head: tripleForm.head.trim(),
        relation: tripleForm.relation.trim(),
        tail: tripleForm.tail.trim(),
        confidence: Number(tripleForm.confidence),
        head_type: tripleForm.head_type.trim() || '食材',
        tail_type: tripleForm.tail_type.trim() || '食材',
        source: tripleForm.source.trim() || '用户录入',
        evidence: tripleForm.evidence.trim(),
      })
      success.value = '已新增一条知识四元组。'
    } else if (editingTripleId.value != null) {
      await api.kgUpdateTriple({
        id: editingTripleId.value,
        head: tripleForm.head.trim(),
        relation: tripleForm.relation.trim(),
        tail: tripleForm.tail.trim(),
        confidence: Number(tripleForm.confidence),
        head_type: tripleForm.head_type.trim() || '食材',
        tail_type: tripleForm.tail_type.trim() || '食材',
        source: tripleForm.source.trim() || '用户录入',
        evidence: tripleForm.evidence.trim(),
      })
      success.value = '已更新知识四元组（编号 ' + editingTripleId.value + '）。'
    }
    tripleDialog.value = false
    await load(selectedId.value)
  } catch (cause) {
    tripleError.value = cause instanceof Error ? cause.message : '保存失败'
  } finally {
    tripleSaving.value = false
  }
}

function requestDeleteTriple(item: KgTriple): void {
  error.value = ''
  tripleDeleteTargets.value = [item]
  tripleDeleteDialog.value = true
}

function requestBatchDeleteTriples(): void {
  error.value = ''
  const picked = currentTripleItems.value.filter(item => selectedTripleIds.value.includes(item.id))
  if (!picked.length) {
    error.value = '请先勾选至少一条要删除的营养食谱三元组'
    return
  }
  tripleDeleteTargets.value = picked
  tripleDeleteDialog.value = true
}

async function confirmDeleteTriples(): Promise<void> {
  if (!tripleDeleteTargets.value.length || tripleDeleting.value) return
  tripleDeleting.value = true
  error.value = ''
  try {
    const targets = tripleDeleteTargets.value
    if (targets.length === 1) {
      summary.value = await api.kgDeleteTriple(targets[0].id)
      success.value = `已删除营养食谱三元组「${targets[0].head} - ${targets[0].relation} - ${targets[0].tail}」。`
    } else {
      summary.value = await api.kgBatchDeleteTriples(targets.map(t => t.id))
      success.value = `已批量删除 ${targets.length} 条营养食谱三元组。`
    }
    selectedTripleIds.value = []
    tripleDeleteTargets.value = []
    tripleDeleteDialog.value = false
    await load(selectedId.value)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '删除失败'
    tripleDeleteDialog.value = false
  } finally {
    tripleDeleting.value = false
  }
}

async function fuzzySearchManage(nextPage = 1): Promise<void> {
  search.value = manageSearch.value
  selectedTripleIds.value = []
  await searchTriples(nextPage)
}

async function clearManageSearch(): Promise<void> {
  manageSearch.value = ''
  search.value = ''
  selectedTripleIds.value = []
  await searchTriples(1)
}

function count(value?: number): string { return (value ?? 0).toLocaleString('zh-CN') }

async function searchTriples(nextPage = 1): Promise<void> {
  page.value = nextPage
  try {
    if (selectedDataset.value === 'foodcom') {
      foodcomTriples.value = await api.foodcomGraphTriples(search.value, page.value)
    } else {
      const minC = filterMinConf.value === '' ? undefined : Number(filterMinConf.value)
      triples.value = await api.kgTriples(selectedId.value, search.value, page.value, filterRelation.value, minC)
    }
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '检索失败' }
}

function downloadTemplate(): void {
  const csv = '\uFEFFhead,relation,tail,evidence,head_type,tail_type\n鸡胸肉西兰花藜麦碗,包含食材,鸡胸肉,鸡胸肉作为主蛋白来源,食谱,食材\n豆腐,推荐搭配,香菇,豆制品与菌菇鲜味互补且低钠高纤,食材,食材\n'
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = '营养食谱三元组模板.csv'
  link.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="kg-page">
    <div class="kg-heading">
      <div>
        <p class="kg-eyebrow">USER NUTRITION KNOWLEDGE MANAGEMENT</p>
        <h2>用户营养知识管理</h2>
        <p>接入营养知识图谱数据，提供数据管理、上传格式校验、检索查询以及统计与可视化分析。</p>
      </div>
      <div class="kg-head-ops">
        <button class="kg-light-button" type="button" @click="downloadTemplate">下载食谱三元组 CSV 模板</button>
        <button class="kg-light-button" type="button" @click="emit('open-graph')">图谱关联分析 ↗</button>
      </div>
    </div>

    <!-- 三个独立清晰的子视图切换：功能模块主页 / 导入食谱三元组与四元组列表 / 查询与统计 -->
    <nav class="kg-view-tabs" aria-label="用户营养知识管理子视图">
      <button type="button" :class="{ active: subView === 'home' }" @click="subView = 'home'">
        <span>01</span>
        <div><strong>功能模块主页</strong><small>不同营养食谱数据集接入与概览</small></div>
      </button>
      <button type="button" :class="{ active: subView === 'upload' }" @click="subView = 'upload'">
        <span>02</span>
        <div><strong>数据管理</strong><small>导入食谱三元组与 LLM 置信度评估</small></div>
      </button>
      <button type="button" :class="{ active: subView === 'stats' }" @click="subView = 'stats'">
        <span>03</span>
        <div><strong>查询与统计分析</strong><small>多条件检索 + 置信度/实体可视化统计</small></div>
      </button>
    </nav>

    <p v-if="error" class="kg-error" role="alert">{{ error }}</p>
    <p v-if="success" class="kg-success" role="status">{{ success }}</p>
    <p v-if="datasetNotice" class="kg-success" role="status">{{ datasetNotice }}</p>

    <div v-if="loading" class="kg-empty">正在读取营养知识图谱数据集…</div>

    <!-- ==================== 视图 1：功能模块主页 ==================== -->
    <template v-else-if="subView === 'home'">
      <section class="kg-datasets">
        <div class="kg-section-title">
          <span class="kg-step">01</span>
          <div><h3>已接入营养食谱数据集列表</h3><p>集中管理多套不同营养食谱知识数据集，点击卡片即可切换查看对应的图谱规模、来源与三元组明细。</p></div>
        </div>
        <div class="kg-dataset-grid">
          <button v-if="foodcom?.available" class="kg-dataset-card" :class="{ active: selectedDataset === 'foodcom' }" :aria-pressed="selectedDataset === 'foodcom'" @click="changeDataset('foodcom')">
            <span class="kg-dataset-top"><strong>中文菜谱数据</strong><em>已接入</em></span>
            <span class="kg-dataset-kind">真实食谱索引 · 默认数据集</span>
            <span class="kg-dataset-meta">{{ count(foodcom.recipe_count) }} 道食谱 · {{ count(foodcom.ingredient_count) }} 种食材</span>
            <small>{{ foodcom.source ?? '中文菜谱' }}</small>
          </button>
          <button v-for="item in summary?.datasets ?? []" :key="item.id" class="kg-dataset-card" :class="{ active: selectedDataset === item.id }" :aria-pressed="selectedDataset === item.id" @click="changeDataset(item.id)">
            <span class="kg-dataset-top"><strong>{{ item.name }}</strong><em>已导入</em></span>
            <span class="kg-dataset-kind">营养食谱三元组数据集</span>
            <span class="kg-dataset-meta">{{ count(item.triple_count) }} 条三元组 · {{ item.filename }}</span>
            <small>{{ item.source }} · {{ item.imported_at.slice(0, 10) }}</small>
          </button>
        </div>

        <form v-if="selectedDataset !== 'foodcom'" class="kg-rename" @submit.prevent="saveName">
          <label>当前数据集名称<input v-model="renameName" maxlength="100" aria-label="当前数据集名称" placeholder="输入新的数据集名称"></label>
          <button type="submit" :disabled="renaming || !renameName.trim()">{{ renaming ? '保存中…' : '保存名称' }}</button>
          <button class="kg-delete-trigger" type="button" @click="deleteDialog = true">删除数据集</button>
          <small>重命名只修改显示名称；删除将移除该数据集四元组及关联分析任务。</small>
        </form>
      </section>

      <section v-if="selectedDataset === 'foodcom' && foodcom?.available" class="kg-foodcom-overview">
        <div class="kg-foodcom-head">
          <div class="kg-section-title"><span class="kg-step">02</span><div><h3>图谱概览 · 中文菜谱</h3><p>基于真实食谱与食材组成关系构建的营养二部图。</p></div></div>
          <div class="kg-quick-btns">
            <button class="kg-light-button" type="button" @click="subView = 'stats'">进入查询与统计 →</button>
            <button class="kg-light-button" type="button" @click="emit('open-foodcom')">查看真实食谱明细 →</button>
          </div>
        </div>
        <div class="kg-status"><span class="kg-status-dot"></span><div><strong>当前选中：中文菜谱基础索引</strong><small>{{ foodcom.source }} · {{ foodcom.source_file }}</small></div></div>
        <div class="kg-stats">
          <article><span>食谱节点</span><strong>{{ count(foodcom.recipe_count) }}</strong><small>真实食谱记录</small></article>
          <article><span>食材节点</span><strong>{{ count(foodcom.ingredient_count) }}</strong><small>原始食材名称</small></article>
          <article><span>小众食材</span><strong>{{ count(foodcom.tail_count) }}</strong><small>出现频次 ≤ {{ foodcom.tail_threshold }}</small></article>
          <article><span>食材与食谱关联</span><strong>{{ count(foodcom.link_count) }}</strong><small>食谱组成关系</small></article>
        </div>
        <div class="kg-foodcom-examples">
          <div><h4>高频食材示例</h4><p v-for="item in foodcom.top_ingredients?.slice(0, 5)" :key="item.id"><strong>{{ item.name }}</strong><span>{{ count(item.frequency) }} 道食谱</span></p></div>
          <div><h4>小众食材示例</h4><p v-for="item in foodcom.tail_examples?.slice(0, 5)" :key="item.id"><strong>{{ item.name }}</strong><span>{{ count(item.frequency) }} 道食谱</span></p></div>
        </div>
      </section>

      <section v-else-if="selectedDataset !== 'foodcom' && summary?.available" class="kg-overview">
        <div class="kg-foodcom-head">
          <div class="kg-section-title"><span class="kg-step">02</span><div><h3>营养知识图谱概览 · {{ summary.dataset?.name }}</h3><p>支持四元组增删改查、格式检查导入以及多维统计可视化。</p></div></div>
          <div class="kg-quick-btns">
            <button class="kg-light-button" type="button" @click="subView = 'upload'">进入数据管理 →</button>
            <button class="kg-light-button" type="button" @click="subView = 'stats'">查看统计分析 →</button>
          </div>
        </div>
        <div class="kg-status">
          <span class="kg-status-dot"></span>
          <div><strong>本地营养知识图谱已就绪</strong><small>{{ summary.dataset?.name }} · {{ summary.dataset?.filename }} · {{ summary.dataset?.source }}</small></div>
          <span class="kg-status-date">{{ summary.dataset?.imported_at.slice(0, 10) }}</span>
        </div>
        <div class="kg-stats">
          <article><span>实体节点</span><strong>{{ count(summary.node_count) }}</strong><small>按名称与类别去重</small></article>
          <article><span>知识四元组</span><strong>{{ count(summary.edge_count) }}</strong><small>含置信度关系记录</small></article>
          <article><span>实体类型</span><strong>{{ summary.entity_type_count }}</strong><small>节点类别数</small></article>
          <article><span>平均置信度</span><strong>{{ ((summary.average_confidence ?? 0) * 100).toFixed(1) }}%</strong><small>区间 {{ ((summary.min_confidence ?? 0) * 100).toFixed(0) }}%–{{ ((summary.max_confidence ?? 0) * 100).toFixed(0) }}%</small></article>
        </div>
      </section>
    </template>

    <!-- ==================== 视图 2：上传格式检查 + 四元组 CRUD 列表 ==================== -->
    <template v-else-if="subView === 'upload'">
      <section class="kg-upload">
        <div class="kg-section-title">
          <span class="kg-step">01</span>
          <div><h3>导入食谱三元组与 LLM 置信度评估</h3><p>选择 CSV 或 JSON 食谱三元组文件后，系统自动检查格式并由大语言模型（LLM）给出每条三元组的 [0, 1] 置信度信息，核验无误后入库构建图谱。</p></div>
        </div>
        <div class="kg-upload-grid">
          <label class="kg-file-box" for="kg-file">
            <input id="kg-file" type="file" accept=".csv,.json,text/csv,application/json" @change="pick">
            <span class="kg-upload-icon">↑</span>
            <strong>{{ file ? file.name : '选择营养食谱三元组文件' }}</strong>
            <small>{{ file ? (file.size / 1024).toFixed(1) + ' KB · ' + (validating ? '正在校验并由 LLM 评估置信度…' : '已完成检查') : '点击选择 CSV / JSON 食谱三元组文件，最大 20 MB' }}</small>
          </label>
          <div class="kg-upload-fields">
            <label>数据集名称 <b class="kg-required">*</b><input v-model="name" maxlength="100" placeholder="选择文件后填写食谱数据集名称"></label>
            <label>食材类别<input v-model="source" maxlength="300" placeholder="例如：绿叶蔬菜 / 禽肉蛋白 / 全谷物"></label>
            <div class="kg-llm-conf-row">
              <label class="kg-llm-toggle">
                <input v-model="useLlmConfidence" type="checkbox" @change="revalidateCurrentFile">
                <span>由 LLM 自动给出三元组置信度信息</span>
              </label>
              <select
                v-model="selectedModelId"
                class="kg-llm-select"
                :disabled="!useLlmConfidence"
                aria-label="选择置信度评估大模型"
                @change="revalidateCurrentFile"
              >
                <option v-for="m in confidenceModels" :key="m.id" :value="m.id">
                  {{ m.label }}（{{ m.provider || (m.model_type === 'api' ? 'API' : '本地') }}）
                </option>
                <option v-if="!confidenceModels.length" value="">deepseek-v3.2（默认）</option>
              </select>
            </div>
            <button class="kg-primary-button" type="button" :disabled="busy || validating || (validation != null && !validation.valid)" @click="upload">{{ busy ? '正在导入…' : '通过检查并构建图谱' }} <span>→</span></button>
          </div>
        </div>
        <p class="kg-format">食谱三元组必需字段：<code>head</code>（起始实体）、<code>relation</code>（关系）、<code>tail</code>（目标实体）；<code>confidence</code>（置信度 0–1）可由上方选定的 LLM 自动评估生成，可选列：<code>evidence</code>、<code>source</code>、<code>head_type</code>、<code>tail_type</code>。</p>

        <!-- 格式检查与 LLM 置信度结果面板 -->
        <div v-if="validation" class="kg-check-panel" :class="validation.valid ? 'ok' : 'fail'">
          <div class="kg-check-head">
            <strong>{{ validation.valid ? '✓ 食谱三元组检查通过' : '✕ 格式检查发现异常' }}</strong>
            <span>格式：{{ validation.format }} · 总行数 {{ validation.total_rows }} · 合法 {{ validation.valid_rows }} · 异常 {{ validation.error_rows }}</span>
          </div>
          <p v-if="validation.llm_scored && validation.scoring_note" class="kg-llm-note">
            <b>LLM 置信度评估（{{ validation.model_used }}）：</b>{{ validation.scoring_note }}
          </p>
          <div class="kg-check-list">
            <div v-for="chk in validation.checks" :key="chk.name" class="kg-check-item" :class="chk.passed ? 'pass' : 'err'">
              <b>{{ chk.passed ? '通过' : '未通过' }}</b>
              <span>{{ chk.name }}</span>
              <small>{{ chk.detail }}</small>
            </div>
          </div>
          <div v-if="validation.errors.length" class="kg-check-errors">
            <strong>错误行明细：</strong>
            <ul><li v-for="errLine in validation.errors" :key="errLine">{{ errLine }}</li></ul>
          </div>
          <div v-if="validation.preview.length" class="kg-preview-wrap">
            <small>合法食谱三元组与置信度预览（前 {{ validation.preview.length }} 条）：</small>
            <table class="kg-mini-table">
              <thead><tr><th>起始实体</th><th>关系</th><th>目标实体</th><th>{{ validation.llm_scored ? '置信度（LLM 给出）' : '置信度' }}</th><th>食材类别</th></tr></thead>
              <tbody>
                <tr v-for="(row, i) in validation.preview" :key="i">
                  <td>{{ row.head }}</td><td><span class="kg-relation">{{ row.relation }}</span></td><td>{{ row.tail }}</td>
                  <td><span class="kg-confidence">{{ (row.confidence * 100).toFixed(0) }}%</span></td>
                  <td><span class="kg-cat-pill">{{ formatIngredientCategory(row) }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- 大型食谱三元组子图预览 -->
          <div v-if="previewSubgraph.nodes.length" class="kg-subgraph-card">
            <div class="kg-subgraph-head">
              <div>
                <strong>食谱三元组子图预览</strong>
                <small>直观展示本次导入的食谱、食材类别、营养标签与 LLM 置信度关联结构（点击节点可查看关联证据）</small>
              </div>
              <div class="kg-subgraph-legend">
                <span><i class="dot-recipe"></i>食谱节点</span>
                <span><i class="dot-ing"></i>食材 / 属性节点</span>
                <span>共 {{ previewSubgraph.nodes.length }} 节点 · {{ previewSubgraph.edges.length }} 条三元组</span>
              </div>
            </div>
            <svg class="kg-subgraph-svg" viewBox="0 0 980 390" role="img" aria-label="食谱三元组子图预览">
              <defs>
                <marker id="kg-arrow" viewBox="0 0 10 10" refX="26" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#78abc9" />
                </marker>
                <marker id="kg-arrow-active" viewBox="0 0 10 10" refX="26" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#0f6ea3" />
                </marker>
              </defs>
              <g v-for="edge in previewSubgraph.edges" :key="edge.id">
                <line
                  :x1="edge.source.x"
                  :y1="edge.source.y"
                  :x2="edge.target.x"
                  :y2="edge.target.y"
                  :stroke="selectedPreviewNode && (edge.source.id === selectedPreviewNode || edge.target.id === selectedPreviewNode) ? '#0f6ea3' : '#96c2dc'"
                  :stroke-width="selectedPreviewNode && (edge.source.id === selectedPreviewNode || edge.target.id === selectedPreviewNode) ? 2.6 : 1.7"
                  :stroke-dasharray="edge.relation === '推荐搭配' ? '5 4' : undefined"
                  :marker-end="selectedPreviewNode && (edge.source.id === selectedPreviewNode || edge.target.id === selectedPreviewNode) ? 'url(#kg-arrow-active)' : 'url(#kg-arrow)'"
                />
                <rect
                  :x="edge.mx - 44"
                  :y="edge.my - 11"
                  width="88"
                  height="20"
                  rx="10"
                  fill="#ffffff"
                  :stroke="selectedPreviewNode && (edge.source.id === selectedPreviewNode || edge.target.id === selectedPreviewNode) ? '#1688c0' : '#cfe3f0'"
                  stroke-width="1"
                />
                <text :x="edge.mx" :y="edge.my + 3" text-anchor="middle" class="kg-sg-edge-text">
                  {{ edge.relation }} {{ (edge.confidence * 100).toFixed(0) }}%
                </text>
              </g>
              <g
                v-for="node in previewSubgraph.nodes"
                :key="node.id"
                class="kg-sg-node"
                @click="selectedPreviewNode = selectedPreviewNode === node.id ? null : node.id"
              >
                <rect
                  :x="node.x - (node.isRecipe ? 78 : 54)"
                  :y="node.y - (node.isRecipe ? 24 : 20)"
                  :width="node.isRecipe ? 156 : 108"
                  :height="node.isRecipe ? 48 : 40"
                  :rx="node.isRecipe ? 14 : 11"
                  :fill="node.isRecipe ? '#0f6ea3' : (selectedPreviewNode === node.id ? '#e1f3fc' : '#ffffff')"
                  :stroke="selectedPreviewNode === node.id ? '#0f6ea3' : (node.isRecipe ? '#0a5580' : '#7cb8da')"
                  :stroke-width="selectedPreviewNode === node.id ? 2.5 : 1.6"
                />
                <text
                  :x="node.x"
                  :y="node.y - 2"
                  text-anchor="middle"
                  :class="node.isRecipe ? 'kg-sg-node-title-light' : 'kg-sg-node-title'"
                >{{ node.label }}</text>
                <text
                  :x="node.x"
                  :y="node.y + 13"
                  text-anchor="middle"
                  :class="node.isRecipe ? 'kg-sg-node-sub-light' : 'kg-sg-node-sub'"
                >{{ node.category }}</text>
              </g>
            </svg>
            <div v-if="activePreviewEdges.length" class="kg-subgraph-foot">
              <span class="kg-sg-foot-label">{{ selectedPreviewNode ? `节点「${selectedPreviewNode}」关联三元组：` : '代表性食谱三元组依据：' }}</span>
              <span v-for="e in activePreviewEdges" :key="e.id" class="kg-sg-triple-chip">
                &lt;{{ e.source.label }}, {{ e.relation }}, {{ e.target.label }}, {{ (e.confidence * 100).toFixed(0) }}%&gt;
              </span>
            </div>
          </div>
        </div>
      </section>

      <section class="kg-datasets">
        <div class="kg-section-title">
          <span class="kg-step">02</span>
          <div><h3>四元组数据集管理</h3><p>集中管理已上传的营养知识四元组数据集，支持切换当前数据集、在线重命名或删除整个数据集。</p></div>
        </div>
        <div v-if="(summary?.datasets ?? []).length" class="kg-dataset-grid">
          <button v-for="item in summary?.datasets ?? []" :key="item.id" class="kg-dataset-card" :class="{ active: selectedDataset === item.id }" :aria-pressed="selectedDataset === item.id" @click="changeDataset(item.id)">
            <span class="kg-dataset-top"><strong>{{ item.name }}</strong><em>编号 {{ item.id }}</em></span>
            <span class="kg-dataset-kind">四元组数据集 · {{ count(item.triple_count) }} 条</span>
            <span class="kg-dataset-meta">{{ item.filename }}</span>
            <small>{{ item.source }} · {{ item.imported_at.slice(0, 10) }}</small>
          </button>
        </div>
        <p v-else class="kg-empty">尚未上传四元组数据集，请在上方上传 CSV 或 JSON 文件并通过格式检查后入库。</p>
        <form v-if="selectedDataset !== 'foodcom'" class="kg-rename" @submit.prevent="saveName">
          <label>数据集重命名<input v-model="renameName" maxlength="100" aria-label="数据集重命名" placeholder="输入新的数据集名称"></label>
          <button type="submit" :disabled="renaming || !renameName.trim()">{{ renaming ? '保存中…' : '保存名称' }}</button>
          <button class="kg-delete-trigger" type="button" @click="deleteDialog = true">删除该数据集</button>
          <small>支持数据集级别的切换、改名与删除，下方可继续维护该数据集内的单条四元组。</small>
        </form>
      </section>

      <section class="kg-table-section">
        <div class="kg-table-top">
          <div class="kg-section-title">
            <span class="kg-step">03</span>
            <div>
              <h3>营养食谱三元组管理列表</h3>
              <p>当前数据集：<strong>{{ selectedDataset === 'foodcom' ? '中文菜谱（只读基础索引）' : summary?.dataset?.name }}</strong>（支持增加、修改、删除确认、复选框批量删除与模糊查询）</p>
            </div>
          </div>
          <div class="kg-crud-toolbar">
            <div class="kg-cs-inline">
              <CardSelect
                :model-value="selectedDataset"
                :options="datasetSelectorOptions"
                variant="popover"
                :columns="1"
                aria-label="切换管理数据集"
                @update:model-value="val => changeDataset(val === 'foodcom' ? 'foodcom' : Number(val))"
              />
            </div>
            <form v-if="selectedDataset !== 'foodcom'" class="kg-fuzzy-form" @submit.prevent="fuzzySearchManage(1)">
              <input v-model="manageSearch" class="kg-fuzzy-input" placeholder="模糊查询食谱、食材、关系或证据" aria-label="模糊查询营养食谱三元组">
              <button type="submit" class="kg-fuzzy-btn">模糊查询</button>
              <button v-if="manageSearch" type="button" class="kg-fuzzy-clear" @click="clearManageSearch">清空</button>
            </form>
            <button
              v-if="selectedDataset !== 'foodcom'"
              class="kg-batch-del-btn"
              type="button"
              :disabled="!selectedTripleIds.length"
              @click="requestBatchDeleteTriples"
            >批量删除{{ selectedTripleIds.length ? `（已选 ${selectedTripleIds.length} 条）` : '' }}</button>
            <button v-if="selectedDataset !== 'foodcom'" class="kg-primary-sm" type="button" @click="openCreateTriple">＋ 新增四元组</button>
          </div>
        </div>

        <div v-if="selectedDataset === 'foodcom'" class="kg-table-scroll">
          <table>
            <thead><tr><th>食谱 ID</th><th>起始实体（食谱）</th><th>关系</th><th>目标实体（食材）</th><th>置信度 / 频次</th><th>来源</th></tr></thead>
            <tbody>
              <tr v-for="item in foodcomTriples?.items" :key="item.recipe_id + '-' + item.ingredient_id">
                <td class="kg-muted">{{ item.recipe_id }}</td>
                <td><strong>{{ item.recipe_name }}</strong><small>食谱</small></td>
                <td><span class="kg-relation">包含食材</span></td>
                <td><strong>{{ item.ingredient_name }}</strong><small>食材</small></td>
                <td>{{ count(item.ingredient_frequency) }} 道食谱共现</td>
                <td>中文菜谱索引</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="kg-table-scroll">
          <table>
            <thead>
              <tr>
                <th class="kg-col-check">
                  <input
                    type="checkbox"
                    aria-label="全选当前页三元组"
                    :checked="allCurrentSelected"
                    @change="toggleSelectAllTriples(($event.target as HTMLInputElement).checked)"
                  >
                </th>
                <th>ID</th><th>起始实体</th><th>关系</th><th>目标实体</th><th>置信度</th><th>来源与证据</th><th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in triples?.items" :key="item.id" :class="{ 'kg-row-selected': selectedTripleIds.includes(item.id) }">
                <td class="kg-col-check">
                  <input
                    type="checkbox"
                    :aria-label="'选择三元组 ' + item.id"
                    :checked="selectedTripleIds.includes(item.id)"
                    @change="toggleSelectTriple(item.id, ($event.target as HTMLInputElement).checked)"
                  >
                </td>
                <td class="kg-muted">{{ item.id }}</td>
                <td><strong>{{ item.head }}</strong><small>{{ item.head_type }}</small></td>
                <td><span class="kg-relation">{{ item.relation }}</span></td>
                <td><strong>{{ item.tail }}</strong><small>{{ item.tail_type }}</small></td>
                <td><span class="kg-confidence">{{ ((item.confidence ?? 0) * 100).toFixed(0) }}%</span></td>
                <td class="kg-evidence"><b>{{ item.source }}</b><br>{{ item.evidence || '未提供原文证据' }}</td>
                <td class="kg-row-ops">
                  <button type="button" class="kg-op-edit" @click="openEditTriple(item)">修改</button>
                  <button type="button" class="kg-op-del" @click="requestDeleteTriple(item)">删除</button>
                </td>
              </tr>
              <tr v-if="!triples?.items.length"><td colspan="8" class="kg-table-empty">没有匹配的营养食谱三元组记录，可调整模糊查询词或点击上方“新增四元组”录入。</td></tr>
            </tbody>
          </table>
        </div>
        <div class="kg-pagination">
          <span>共 {{ count(selectedDataset === 'foodcom' ? foodcomTriples?.total : triples?.total) }} 条 · 第 {{ page }} / {{ totalPages }} 页</span>
          <div><button :disabled="page <= 1" @click="searchTriples(page - 1)">上一页</button><button :disabled="page >= totalPages" @click="searchTriples(page + 1)">下一页</button></div>
        </div>
      </section>
    </template>

    <!-- ==================== 视图 3：查询与统计分析 ==================== -->
    <template v-else>
      <section class="kg-insights">
        <div class="kg-table-top">
          <div class="kg-section-title">
            <span class="kg-step">01</span>
            <div><h3>营养知识图谱统计与可视化分析</h3><p>点击下方数据集卡片即可切换统计对象，从置信度分布、实体类型、关系类别与核心高频实体多维分析图谱结构。</p></div>
          </div>
        </div>
        <div class="kg-stats-ds-cards">
          <CardSelect
            :model-value="selectedDataset"
            :options="datasetSelectorOptions"
            variant="cards"
            :columns="3"
            aria-label="切换统计数据集"
            @update:model-value="val => changeDataset(val === 'foodcom' ? 'foodcom' : Number(val))"
          />
        </div>

        <template v-if="selectedDataset === 'foodcom' && foodcomStats?.available">
          <div class="kg-stats kg-foodcom-graph-stats">
            <article><span>节点总数</span><strong>{{ count(foodcomStats.node_count) }}</strong><small>食谱 + 食材</small></article>
            <article><span>关系总数</span><strong>{{ count(foodcomStats.edge_count) }}</strong><small>真实食谱组成</small></article>
            <article><span>实体类型</span><strong>{{ foodcomStats.entity_type_count }}</strong><small>食谱、食材</small></article>
            <article><span>关系类型</span><strong>{{ foodcomStats.relation_type_count }}</strong><small>包含食材</small></article>
          </div>
          <div class="kg-insight-grid">
            <article class="kg-chart-card">
              <div class="kg-card-head"><div><span>INGREDIENT FREQUENCY</span><h4>食材出现频次分布</h4></div></div>
              <div class="kg-bars">
                <div v-for="item in foodcomStats.frequency_bins" :key="item.label" class="kg-bar-item">
                  <span class="kg-bar-count">{{ count(item.count) }}</span>
                  <div class="kg-bar-track"><div :style="{ height: Math.max(4, item.count / maxFoodBin * 100) + '%' }"></div></div>
                  <small>{{ item.label }}</small>
                </div>
              </div>
            </article>
            <div class="kg-type-stack">
              <article class="kg-type-card"><div class="kg-card-head"><div><span>NODE TYPES</span><h4>实体类型分布</h4></div></div><div class="kg-chips"><span v-for="item in foodcomStats.node_types" :key="item.name">{{ item.name }} <b>{{ count(item.count) }}</b></span></div></article>
              <article class="kg-type-card"><div class="kg-card-head"><div><span>RELATION TYPES</span><h4>关系类型分布</h4></div></div><div class="kg-chips relation"><span v-for="item in foodcomStats.relation_types" :key="item.name">{{ item.name }} <b>{{ count(item.count) }}</b></span></div></article>
            </div>
          </div>
        </template>

        <template v-else-if="summary?.available">
          <div class="kg-stats">
            <article><span>实体节点</span><strong>{{ count(summary.node_count) }}</strong><small>去重后节点数</small></article>
            <article><span>四元组总数</span><strong>{{ count(summary.edge_count) }}</strong><small>带置信度关系</small></article>
            <article><span>平均置信度</span><strong>{{ ((summary.average_confidence ?? 0) * 100).toFixed(1) }}%</strong><small>最高 {{ ((summary.max_confidence ?? 0) * 100).toFixed(0) }}%</small></article>
            <article><span>实体 / 关系类别</span><strong>{{ summary.entity_type_count }} / {{ summary.relation_type_count }}</strong><small>结构多样性</small></article>
          </div>
          <div class="kg-insight-grid">
            <article class="kg-chart-card">
              <div class="kg-card-head"><div><span>CONFIDENCE DISTRIBUTION</span><h4>四元组置信度分布</h4></div><strong>均值 {{ ((summary.average_confidence ?? 0) * 100).toFixed(1) }}%</strong></div>
              <div class="kg-bars">
                <div v-for="item in bins" :key="item.label" class="kg-bar-item">
                  <span class="kg-bar-count">{{ item.count }}</span>
                  <div class="kg-bar-track"><div :style="{ height: Math.max(4, item.count / maxBin * 100) + '%' }"></div></div>
                  <small>{{ item.label }}</small>
                </div>
              </div>
            </article>
            <article class="kg-chart-card">
              <div class="kg-card-head"><div><span>CORE ENTITIES TOP 10</span><h4>高频核心实体分布</h4></div><small>按关联度数排序</small></div>
              <div class="kg-hbar-list">
                <div v-for="ent in (summary.top_entities ?? []).slice(0, 7)" :key="ent.name + ent.type" class="kg-hbar-row">
                  <span class="kg-hbar-label">{{ ent.name }} <small>{{ ent.type }}</small></span>
                  <div class="kg-hbar-track"><i :style="{ width: Math.max(8, ent.degree / maxTopDegree * 100) + '%' }"></i></div>
                  <b>{{ ent.degree }}</b>
                </div>
              </div>
            </article>
          </div>
          <div class="kg-type-pair">
            <article class="kg-type-card"><div class="kg-card-head"><div><span>NODE TYPES</span><h4>实体类型分布</h4></div><small>{{ summary.entity_type_count }} 类</small></div><div class="kg-chips"><span v-for="item in summary.node_types" :key="item.name">{{ item.name }} <b>{{ item.count }}</b></span></div></article>
            <article class="kg-type-card"><div class="kg-card-head"><div><span>RELATION TYPES</span><h4>关系类型分布</h4></div><small>{{ summary.relation_type_count }} 类</small></div><div class="kg-chips relation"><span v-for="item in summary.relation_types" :key="item.name">{{ item.name }} <b>{{ item.count }}</b></span></div></article>
          </div>
        </template>
      </section>

      <section class="kg-table-section">
        <div class="kg-table-top">
          <div class="kg-section-title"><span class="kg-step">02</span><div><h3>四元组多条件检索</h3><p>按实体关键词、关系类型与置信度阈值精准查询知识依据。</p></div></div>
          <form class="kg-search kg-search-multi" @submit.prevent="searchTriples(1)">
            <input v-model="search" placeholder="输入实体、关系或证据关键词" aria-label="检索四元组">
            <select v-if="selectedDataset !== 'foodcom'" v-model="filterRelation" aria-label="筛选关系类型">
              <option value="">全部关系</option>
              <option v-for="r in summary?.relation_types ?? []" :key="r.name" :value="r.name">{{ r.name }}（{{ r.count }}）</option>
            </select>
            <select v-if="selectedDataset !== 'foodcom'" v-model="filterMinConf" aria-label="筛选置信度">
              <option value="">全部置信度</option>
              <option value="0.6">置信度 ≥ 60%</option>
              <option value="0.8">置信度 ≥ 80%</option>
              <option value="0.9">置信度 ≥ 90%</option>
            </select>
            <button type="submit">查询</button>
          </form>
        </div>

        <div v-if="selectedDataset === 'foodcom'" class="kg-table-scroll">
          <table>
            <thead><tr><th>食谱 ID</th><th>起始实体（食谱）</th><th>关系</th><th>目标实体（食材）</th><th>频次</th><th>来源</th></tr></thead>
            <tbody>
              <tr v-for="item in foodcomTriples?.items" :key="item.recipe_id + '-' + item.ingredient_id">
                <td class="kg-muted">{{ item.recipe_id }}</td><td><strong>{{ item.recipe_name }}</strong></td>
                <td><span class="kg-relation">包含食材</span></td><td><strong>{{ item.ingredient_name }}</strong></td>
                <td>{{ count(item.ingredient_frequency) }} 道食谱</td><td>中文菜谱索引</td>
              </tr>
              <tr v-if="!foodcomTriples?.items.length"><td colspan="6" class="kg-table-empty">没有符合条件的食谱组成关系</td></tr>
            </tbody>
          </table>
        </div>
        <div v-else class="kg-table-scroll">
          <table>
            <thead><tr><th>ID</th><th>起始实体</th><th>关系</th><th>目标实体</th><th>置信度</th><th>来源</th><th>原文证据</th></tr></thead>
            <tbody>
              <tr v-for="item in triples?.items" :key="item.id">
                <td class="kg-muted">{{ item.id }}</td>
                <td><strong>{{ item.head }}</strong><small>{{ item.head_type }}</small></td>
                <td><span class="kg-relation">{{ item.relation }}</span></td>
                <td><strong>{{ item.tail }}</strong><small>{{ item.tail_type }}</small></td>
                <td><span class="kg-confidence">{{ ((item.confidence ?? 0) * 100).toFixed(0) }}%</span></td>
                <td>{{ item.source }}</td>
                <td class="kg-evidence">{{ item.evidence || '未提供' }}</td>
              </tr>
              <tr v-if="!triples?.items.length"><td colspan="7" class="kg-table-empty">没有符合检索条件的四元组</td></tr>
            </tbody>
          </table>
        </div>
        <div class="kg-pagination">
          <span>共 {{ count(selectedDataset === 'foodcom' ? foodcomTriples?.total : triples?.total) }} 条 · 第 {{ page }} / {{ totalPages }} 页</span>
          <div><button :disabled="page <= 1" @click="searchTriples(page - 1)">上一页</button><button :disabled="page >= totalPages" @click="searchTriples(page + 1)">下一页</button></div>
        </div>
      </section>
    </template>

    <!-- 删除数据集确认弹窗 -->
    <div v-if="deleteDialog && selectedKgDataset" class="kg-delete-backdrop" @click.self="deleteDialog = false">
      <section class="kg-delete-dialog" role="dialog" aria-modal="true" aria-labelledby="kg-delete-title">
        <span class="kg-delete-icon">!</span>
        <h3 id="kg-delete-title">删除数据集？</h3>
        <p>将永久删除 <strong>{{ selectedKgDataset.name }}</strong>、{{ count(selectedKgDataset.triple_count) }} 条四元组及关联分析任务。此操作无法撤销。</p>
        <div><button type="button" @click="deleteDialog = false">取消</button><button class="kg-delete-confirm" type="button" :disabled="deleting" @click="deleteSelected">{{ deleting ? '删除中…' : '确认删除' }}</button></div>
      </section>
    </div>

    <!-- 删除三元组确认对话框（支持单条删除与复选框批量删除） -->
    <div v-if="tripleDeleteDialog && tripleDeleteTargets.length" class="kg-delete-backdrop" @click.self="tripleDeleteDialog = false">
      <section class="kg-delete-dialog kg-triple-del-dialog" role="dialog" aria-modal="true" aria-labelledby="kg-triple-del-title">
        <span class="kg-delete-icon">!</span>
        <h3 id="kg-triple-del-title">{{ tripleDeleteTargets.length === 1 ? '确认删除该条营养食谱三元组？' : `确认批量删除已选的 ${tripleDeleteTargets.length} 条三元组？` }}</h3>
        <p v-if="tripleDeleteTargets.length === 1">
          即将从当前数据集移除 <strong>&lt;{{ tripleDeleteTargets[0].head }}, {{ tripleDeleteTargets[0].relation }}, {{ tripleDeleteTargets[0].tail }}&gt;</strong>（置信度 {{ ((tripleDeleteTargets[0].confidence ?? 0) * 100).toFixed(0) }}%），删除后无法恢复。
        </p>
        <div v-else class="kg-batch-del-preview">
          <p>即将从当前数据集永久删除以下 {{ tripleDeleteTargets.length }} 条营养食谱三元组记录，此操作不可撤销：</p>
          <ul>
            <li v-for="t in tripleDeleteTargets.slice(0, 5)" :key="t.id">
              <strong>&lt;{{ t.head }}, {{ t.relation }}, {{ t.tail }}&gt;</strong>（置信度 {{ ((t.confidence ?? 0) * 100).toFixed(0) }}%）
            </li>
            <li v-if="tripleDeleteTargets.length > 5">…… 等共 {{ tripleDeleteTargets.length }} 条记录</li>
          </ul>
        </div>
        <div>
          <button type="button" @click="tripleDeleteDialog = false">取消</button>
          <button class="kg-delete-confirm" type="button" :disabled="tripleDeleting" @click="confirmDeleteTriples">{{ tripleDeleting ? '删除中…' : '确认删除' }}</button>
        </div>
      </section>
    </div>

    <!-- 新增/编辑单条四元组弹窗 -->
    <div v-if="tripleDialog" class="kg-delete-backdrop" @click.self="tripleDialog = false">
      <section class="kg-triple-modal" role="dialog" aria-modal="true">
        <div class="kg-triple-head">
          <h3>{{ tripleMode === 'create' ? '新增知识四元组' : '编辑知识四元组（编号 ' + editingTripleId + '）' }}</h3>
          <button type="button" @click="tripleDialog = false">×</button>
        </div>
        <div class="kg-triple-body">
          <div class="kg-triple-row2">
            <label><span class="kg-label-inline">起始实体（Head）<b>*</b></span><input v-model="tripleForm.head" placeholder="如：菠菜"></label>
            <label><span class="kg-label-inline">起始实体类型</span><input v-model="tripleForm.head_type" placeholder="如：食材"></label>
          </div>
          <div class="kg-triple-row2">
            <label><span class="kg-label-inline">关系（Relation）<b>*</b></span><input v-model="tripleForm.relation" placeholder="如：推荐搭配 / 包含食材"></label>
            <label><span class="kg-label-inline">置信度（0–1）<b>*</b></span><input v-model.number="tripleForm.confidence" type="number" min="0" max="1" step="0.01"></label>
          </div>
          <div class="kg-triple-row2">
            <label><span class="kg-label-inline">目标实体（Tail）<b>*</b></span><input v-model="tripleForm.tail" placeholder="如：豆腐 / 铁"></label>
            <label><span class="kg-label-inline">目标实体类型</span><input v-model="tripleForm.tail_type" placeholder="如：食材 / 营养素"></label>
          </div>
          <label>数据来源<input v-model="tripleForm.source" placeholder="如：用户营养知识整理"></label>
          <label>原文证据<textarea v-model="tripleForm.evidence" rows="2" placeholder="可选：记录该知识四元组的文献或数据依据"></textarea></label>
          <p v-if="tripleError" class="kg-error">{{ tripleError }}</p>
        </div>
        <div class="kg-triple-foot">
          <button type="button" class="kg-light-button" @click="tripleDialog = false">取消</button>
          <button type="button" class="kg-primary-sm" :disabled="tripleSaving" @click="saveTriple">{{ tripleSaving ? '保存中…' : '保存四元组' }}</button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.kg-head-ops{display:flex;gap:10px;flex-wrap:wrap}
.kg-view-tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-bottom:18px}
.kg-view-tabs button{display:flex;align-items:center;gap:12px;text-align:left;padding:13px 15px;border:1px solid #efdee5;border-radius:14px;background:#fff;cursor:pointer;transition:all .15s}
.kg-view-tabs button span{width:30px;height:30px;border-radius:9px;display:grid;place-items:center;background:#fcf5f7;color:#513440;font-weight:800;font-size:12px;flex:none}
.kg-view-tabs button strong{display:block;font-size:14px;color:#513440}
.kg-view-tabs button small{display:block;font-size:11px;color:#806572;margin-top:2px}
.kg-view-tabs button.active{border-color:#513440;background:#fcf5f7;box-shadow:0 6px 18px #51344018}
.kg-view-tabs button.active span{background:#a0446b;color:#fff}
.kg-quick-btns{display:flex;gap:8px;flex-wrap:wrap}
.kg-check-panel{margin-top:14px;padding:16px;border-radius:12px;border:1px solid #efdee5;background:#fffafb;display:grid;gap:12px}
.kg-llm-conf-row{grid-column:1/-1;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:9px 12px;border-radius:10px;background:#fffafb;border:1px solid #efdee5}
.kg-llm-toggle{display:inline-flex !important;align-items:center;gap:7px;font-size:12.5px;font-weight:700;color:#513440;cursor:pointer;margin:0}
.kg-llm-toggle input{width:15px;height:15px;accent-color:#513440;margin:0}
.kg-llm-select{min-width:190px;max-width:260px;padding:6px 10px;border:1px solid #d8b3c3;border-radius:8px;background:#fff;color:#513440;font-size:12.5px;font-weight:600}
.kg-llm-note{margin:0;padding:8px 11px;border-radius:9px;background:#fcf5f7;border:1px solid #efdee5;color:#654552;font-size:12.5px}
.kg-check-panel.fail{border-color:#f0c4c4;background:#fff8f8}
.kg-check-head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.kg-check-head strong{font-size:14px;color:#654552}
.kg-check-panel.fail .kg-check-head strong{color:#b93636}
.kg-check-head span{font-size:12px;color:#654552}
.kg-check-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.kg-check-item{display:flex;align-items:center;gap:8px;padding:8px 11px;border-radius:9px;background:#fff;border:1px solid #efdee5;font-size:12px}
.kg-check-item b{padding:2px 7px;border-radius:999px;font-size:11px;background:#fcf5f7;color:#654552;flex:none}
.kg-check-item.err b{background:#fce7e7;color:#bd3535}
.kg-check-item span{font-weight:700;color:#513440}
.kg-check-item small{color:#806572;margin-left:auto}
.kg-check-errors{padding:10px 12px;border-radius:9px;background:#fdecec;color:#9d2d2d;font-size:12px}
.kg-check-errors ul{margin:6px 0 0;padding-left:18px}
.kg-preview-wrap small{display:block;color:#654552;font-size:12px;margin-bottom:6px;font-weight:700}
.kg-mini-table{width:100%;border-collapse:collapse;background:#fff;border-radius:9px;overflow:hidden;font-size:12px}
.kg-mini-table th,.kg-mini-table td{padding:7px 10px;border-bottom:1px solid #fcf5f7;text-align:left}
.kg-mini-table th{background:#fcf5f7;color:#654552}
.kg-cat-pill{display:inline-block;padding:2px 8px;border-radius:999px;background:#fcf5f7;color:#654552;font-size:11.5px;font-weight:700}
.kg-subgraph-card{background:#fff;border:1px solid #efdee5;border-radius:14px;padding:14px 16px;display:grid;gap:10px}
.kg-subgraph-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
.kg-subgraph-head strong{display:block;font-size:14.5px;color:#513440}
.kg-subgraph-head small{display:block;font-size:12px;color:#654552;margin-top:2px}
.kg-subgraph-legend{display:flex;align-items:center;gap:12px;font-size:12px;color:#654552;font-weight:600}
.kg-subgraph-legend span{display:inline-flex;align-items:center;gap:5px}
.kg-subgraph-legend i{display:inline-block;width:10px;height:10px;border-radius:3px}
.kg-subgraph-legend .dot-recipe{background:#654552}
.kg-subgraph-legend .dot-ing{background:#ffffff;border:2px solid #947986}
.kg-subgraph-svg{width:100%;height:auto;min-height:340px;background:radial-gradient(circle at 50% 45%,#fffafb,#fcf5f7);border:1px solid #efdee5;border-radius:12px;display:block}
.kg-sg-node{cursor:pointer}
.kg-sg-node-title{font-size:12.5px;font-weight:700;fill:#513440}
.kg-sg-node-sub{font-size:10.5px;font-weight:600;fill:#654552}
.kg-sg-node-title-light{font-size:12.5px;font-weight:700;fill:#ffffff}
.kg-sg-node-sub-light{font-size:10.5px;font-weight:600;fill:#efdee5}
.kg-sg-edge-text{font-size:10.5px;font-weight:700;fill:#654552}
.kg-subgraph-foot{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding-top:4px;font-size:12px}
.kg-sg-foot-label{font-weight:700;color:#513440}
.kg-sg-triple-chip{padding:3px 9px;border-radius:999px;background:#fcf5f7;border:1px solid #efdee5;color:#654552;font-weight:600;font-size:11.5px}
.kg-crud-toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.kg-llm-picker{min-width:230px;max-width:290px}
.kg-cs-inline{min-width:220px}
.kg-cs-filter{min-width:148px}
.kg-select-inline{padding:8px 12px;border:1px solid #efdee5;border-radius:9px;background:#fff;color:#513440;font-size:13px;font-weight:600}
.kg-fuzzy-form{display:inline-flex;align-items:center;gap:6px}
.kg-fuzzy-input{width:210px;padding:7px 11px;border:1px solid #efdee5;border-radius:9px;background:#fff;color:#513440;font-size:13px;outline:none}
.kg-fuzzy-input:focus{border-color:#513440;box-shadow:0 0 0 3px #51344018}
.kg-fuzzy-btn{border:1px solid #513440;border-radius:9px;background:#fcf5f7;color:#654552;padding:7px 12px;font-size:12.5px;font-weight:700;cursor:pointer}
.kg-fuzzy-btn:hover{background:#efdee5}
.kg-fuzzy-clear{border:1px solid #efdee5;border-radius:9px;background:#fff;color:#654552;padding:7px 10px;font-size:12px;font-weight:600;cursor:pointer}
.kg-batch-del-btn{border:1px solid #f0c2c2;border-radius:9px;background:#fdf0f0;color:#b93131;padding:7px 12px;font-size:12.5px;font-weight:700;cursor:pointer}
.kg-batch-del-btn:hover:not(:disabled){background:#fae0e0}
.kg-batch-del-btn:disabled{opacity:.45;cursor:not-allowed}
.kg-col-check{width:38px;text-align:center}
.kg-col-check input{width:15px;height:15px;accent-color:#513440;cursor:pointer;vertical-align:middle}
.kg-row-selected td{background:#fffafb}
.kg-triple-del-dialog{width:min(500px,100%)}
.kg-batch-del-preview{display:block !important;text-align:left;width:100%;margin-bottom:4px}
.kg-batch-del-preview p{margin:0 0 8px}
.kg-batch-del-preview ul{margin:0;padding:10px 14px 10px 26px;border-radius:10px;background:#faf5f5;border:1px solid #f2d4d4;font-size:12.5px;color:#513440;line-height:1.7}
.kg-label-inline{display:inline-flex;align-items:center;gap:4px}
.kg-primary-sm{border:0;border-radius:9px;background:#a0446b;color:#fff;padding:8px 14px;font-weight:700;font-size:13px;cursor:pointer}
.kg-primary-sm:hover{background:#654552}
.kg-row-ops{white-space:nowrap;display:flex;gap:6px}
.kg-op-edit{border:1px solid #efdee5;background:#fcf5f7;color:#513440;border-radius:7px;padding:4px 9px;font-size:12px;font-weight:700;cursor:pointer}
.kg-op-del{border:1px solid #f4cccc;background:#fdf0f0;color:#be3a3a;border-radius:7px;padding:4px 9px;font-size:12px;font-weight:700;cursor:pointer}
.kg-hbar-list{display:grid;gap:10px;margin-top:8px}
.kg-hbar-row{display:grid;grid-template-columns:150px 1fr 40px;align-items:center;gap:10px;font-size:12.5px}
.kg-hbar-label{color:#000000;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kg-hbar-label small{font-weight:500;color:#000000;margin-left:4px}
.kg-hbar-track{height:10px;background:#fcf5f7;border-radius:999px;overflow:hidden}
.kg-hbar-track i{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,#513440,#654552)}
.kg-hbar-row b{text-align:right;color:#000000;font-weight:800}
/* 统计图表区域全部数值与说明文字统一采用清晰黑色字体 */
.kg-insights .kg-stats article span,
.kg-insights .kg-stats article strong,
.kg-insights .kg-stats article small,
.kg-insights .kg-card-head h4,
.kg-insights .kg-card-head strong,
.kg-insights .kg-card-head small,
.kg-insights .kg-bar-count,
.kg-insights .kg-bar-item small,
.kg-insights .kg-chips span,
.kg-insights .kg-chips b,
.kg-insights .kg-section-title p{color:#000000 !important}
.kg-insights .kg-bar-count{font-weight:800;font-size:13px}
.kg-insights .kg-bar-item small{font-weight:700;font-size:12px}
.kg-insights .kg-stats article span{font-weight:700;font-size:12.5px}
.kg-insights .kg-stats article small{font-size:12px;font-weight:500}
.kg-insights .kg-card-head strong{font-weight:800;background:#fcf5f7 !important}
.kg-insights .kg-chips span{border:1px solid #efdee5}
.kg-type-pair{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}
.kg-search.kg-search-multi{display:flex;gap:10px;flex-wrap:nowrap;align-items:center;width:min(700px,100%);flex:1 1 560px;max-width:740px}
.kg-search.kg-search-multi input{flex:1 1 260px;min-width:220px;height:42px;margin:0;padding:0 12px;border:1px solid #efdee5;border-radius:10px;background:#fff;color:#513440;font-size:13px;box-sizing:border-box}
.kg-search.kg-search-multi select{flex:0 0 156px;width:156px;height:42px;padding:0 10px;border:1px solid #efdee5;border-radius:10px;background:#fff;color:#513440;font-size:13px;box-sizing:border-box}
.kg-search.kg-search-multi button{flex:0 0 88px;width:88px;height:42px;padding:0;border-radius:10px;font-size:13.5px}
@media(max-width:960px){.kg-search.kg-search-multi{flex-wrap:wrap;width:100%}.kg-search.kg-search-multi select{flex:1 1 150px;width:auto}}
.kg-triple-modal{width:min(580px,100%);background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 24px 60px #51344038}
.kg-triple-head{display:flex;justify-content:space-between;align-items:center;padding:15px 20px;border-bottom:1px solid #fcf5f7}
.kg-triple-head h3{margin:0;font-size:17px;color:#513440}
.kg-triple-head button{border:0;background:transparent;font-size:24px;color:#806572;cursor:pointer}
.kg-triple-body{padding:18px 20px;display:grid;gap:12px}
.kg-triple-body label{display:grid;gap:5px;font-size:13px;font-weight:700;color:#513440}
.kg-triple-body label b{color:#c63b3b}
.kg-triple-body input,.kg-triple-body textarea{padding:8px 11px;border:1px solid #efdee5;border-radius:8px;font-size:13px;font-weight:400;color:#513440}
.kg-triple-row2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.kg-triple-foot{display:flex;justify-content:flex-end;gap:10px;padding:13px 20px;border-top:1px solid #fcf5f7;background:#fffafb}
@media(max-width:860px){.kg-view-tabs,.kg-check-list,.kg-type-pair,.kg-triple-row2{grid-template-columns:1fr}}
</style>

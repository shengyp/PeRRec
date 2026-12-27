<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api'
import type {
  IngredientRow,
  NutrientKey,
  Nutrients,
  RecipeQaPredictResult,
  RecipeQaSavedTask,
  Recommendation,
  SubgraphEdge,
  SubgraphNode,
  Summary,
} from '../types'

const props = defineProps<{
  summary: Summary
  ingredients: IngredientRow[]
  nutritionDataset: 'current' | 'demo'
  seedPair?: { first: string; second: string; nonce: number } | null
}>()

defineEmits<{
  (event: 'open-ai-customize', payload: {
    question: string
    recipeId: string
    ingredientIds?: string[]
    targets: Partial<Record<NutrientKey, number>>
    constraints?: Record<string, unknown>
    likes: string[]
    dislikes: string[]
    autoRun?: boolean
  }): void
  (event: 'open-diy-customize', payload: {
    name: string
    servings: number
    parts: { id: string; grams: number }[]
    targets: Partial<Record<NutrientKey, number>>
  }): void
}>()

const keys: NutrientKey[] = ['energy_kcal', 'protein_g', 'fat_g', 'carbs_g', 'fiber_g', 'sodium_mg']

interface ScenarioPreset {
  id: string
  label: string
  badge: string
  kind: 'task_a' | 'task_b'
  question: string
}

// 全部营养目标统一采用区间表示
const presets: ScenarioPreset[] = [
  {
    id: 'task_a_diabetes',
    label: '检索匹配 · 控糖高蛋白餐',
    badge: 'Task A 命中',
    kind: 'task_a',
    question: '为了控制糖尿病，我需要一份能量 450–560 kcal、蛋白质 22–48 g、脂肪 10–22 g、碳水 42–65 g、膳食纤维 4–10 g、钠 ≤ 500 mg 的食谱，喜欢豆腐和羽衣甘蓝，不吃三文鱼。',
  },
  {
    id: 'task_b_hypertension',
    label: '贪心生成 · 高血压严格区间定制',
    badge: 'Task B 生成',
    kind: 'task_b',
    question: '为了控制高血压，我需要一份严格达标的定制食谱：能量 500–550 kcal、蛋白质 22–26 g、脂肪 18–22 g、碳水 55–65 g、膳食纤维 8–12 g、钠 ≤ 400 mg，喜欢三文鱼，绝对不吃豆腐和菠菜。',
  },
  {
    id: 'task_a_low_sodium',
    label: '检索匹配 · 控钠高纤维轻食',
    badge: 'Task A 命中',
    kind: 'task_a',
    question: '需要一份控钠高纤维午餐：能量 400–500 kcal、蛋白质 20–32 g、脂肪 12–22 g、碳水 42–58 g、膳食纤维 7–12 g、钠 ≤ 250 mg，喜欢藜麦和西兰花。',
  },
]

const activeStep = ref<1 | 2 | 3 | 4>(1)
const activePresetId = ref<string>('task_a_diabetes')
const questionText = ref<string>(presets[0]!.question)
const loading = ref(false)
const error = ref('')
const notice = ref('')

const result = ref<RecipeQaPredictResult | null>(null)
const selectedCandidateIndex = ref(0)
const selectedGraphNode = ref<SubgraphNode | null>(null)

// Step 4 pure algorithmic gram tuning (NO LLM!)
const step4Grams = reactive<Record<string, number>>({})
const step4Nutrition = ref<Nutrients | null>(null)

// Saved tasks list & batch export
const savedTasks = ref<RecipeQaSavedTask[]>([])
const selectedTaskIds = ref<number[]>([])
const expandedTaskIds = ref<number[]>([])
const currentSavedForRun = ref(false)

const fmt = (value?: number | null) => value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: 1 })

const nutrientNames: Record<NutrientKey, string> = {
  energy_kcal: '能量 (kcal)',
  protein_g: '蛋白质 (g)',
  fat_g: '脂肪 (g)',
  carbs_g: '碳水化合物 (g)',
  fiber_g: '膳食纤维 (g)',
  sodium_mg: '钠 (mg)',
}

const top3Recipes = computed<Recommendation[]>(() => {
  if (!result.value || !result.value.kg_hit) return []
  return result.value.matched_recipes.slice(0, 3)
})

const activeRecipe = computed<Recommendation | null>(() => {
  if (!top3Recipes.value.length) return null
  return top3Recipes.value[selectedCandidateIndex.value] ?? top3Recipes.value[0] ?? null
})

const activeSubgraph = computed<{ focus: string | null; nodes: SubgraphNode[]; edges: SubgraphEdge[] } | null>(() => {
  if (!result.value) return null
  if (result.value.kg_hit) {
    const recipe = activeRecipe.value
    if (recipe && result.value.subgraphs?.[recipe.id]) return result.value.subgraphs[recipe.id]!
    return result.value.subgraph
  }
  return result.value.task_b?.ingredient_subgraph ?? null
})

// Step 4 ingredients from TGO-IQD
const step4Ingredients = computed(() => result.value?.task_b?.tgo_iqd.ingredients ?? [])

// Recompute nutrition live when sliders move (using proportional scaling from TGO-IQD reference)
const liveStep4Nutrition = computed<Nutrients>(() => {
  if (step4Nutrition.value) return step4Nutrition.value
  const tgo = result.value?.task_b?.tgo_iqd
  if (tgo) return tgo.nutrition
  return { energy_kcal: 0, protein_g: 0, fat_g: 0, carbs_g: 0, fiber_g: 0, sodium_mg: 0 }
})

const step4StructuredAnswer = computed(() => {
  const tb = result.value?.task_b
  if (!tb) return null
  return {
    recipe: tb.generated_name,
    ingredients: tb.tgo_iqd.ingredients.map(ing => ({
      name: ing.name,
      amount_g: Number((step4Grams[ing.id] ?? ing.grams).toFixed(1)),
    })),
    nutrition: Object.fromEntries(
      keys.map(k => [k, Number((liveStep4Nutrition.value[k] ?? 0).toFixed(1))]),
    ) as Nutrients,
  }
})

const step4Checks = computed(() => {
  const tb = result.value?.task_b
  if (!tb) return []
  const constraints = result.value?.parsed.constraints ?? {}
  const targets = result.value?.parsed.targets ?? {}
  const actual = liveStep4Nutrition.value
  return keys.map(k => {
    const c = constraints[k]
    const targetVal = c?.target ?? targets[k]
    const act = actual[k] ?? 0
    let label = '—'
    let passed = true
    let devPct = 0
    if (c) {
      label = c.label
      if (c.op === 'range' && c.min != null && c.max != null) {
        if (act < c.min) { devPct = ((act - c.min) / Math.max(1e-6, c.min)) * 100; passed = Math.abs(devPct) <= 5 }
        else if (act > c.max) { devPct = ((act - c.max) / Math.max(1e-6, c.max)) * 100; passed = Math.abs(devPct) <= 5 }
        else { devPct = 0; passed = true }
      } else if (c.op === 'lte' && c.max != null) {
        if (act > c.max) { devPct = ((act - c.max) / Math.max(1e-6, c.max)) * 100; passed = Math.abs(devPct) <= 5 }
        else { devPct = 0; passed = true }
      } else if (c.op === 'gte' && c.min != null) {
        if (act < c.min) { devPct = ((act - c.min) / Math.max(1e-6, c.min)) * 100; passed = Math.abs(devPct) <= 5 }
        else { devPct = 0; passed = true }
      } else if (targetVal) {
        devPct = ((act - targetVal) / Math.max(1e-6, targetVal)) * 100
        passed = Math.abs(devPct) <= 5
      }
    } else if (targetVal) {
      label = `${fmt(targetVal)}`
      devPct = ((act - targetVal) / Math.max(1e-6, targetVal)) * 100
      passed = Math.abs(devPct) <= 10
    }
    return { key: k, name: nutrientNames[k], targetLabel: label, actual: act, devPct, passed }
  })
})

const parsedIntervalSummary = computed(() => {
  if (!result.value) return []
  const constraints = result.value.parsed.constraints ?? {}
  const targets = result.value.parsed.targets ?? {}
  const out: { key: NutrientKey; label: string; value: string }[] = []
  for (const k of keys) {
    const c = constraints[k]
    if (c?.label) out.push({ key: k, label: nutrientNames[k].split(' ')[0]!, value: c.label })
    else if (targets[k] != null) out.push({ key: k, label: nutrientNames[k].split(' ')[0]!, value: fmt(targets[k]) })
  }
  return out
})

// Anti-overlap radial layout for subgraph
const graphLayout = computed(() => {
  const sg = activeSubgraph.value
  if (!sg || !sg.nodes.length) {
    return {
      nodes: [] as (SubgraphNode & { x: number; y: number; w: number })[],
      edges: [] as { id: string; x1: number; y1: number; x2: number; y2: number; mx: number; my: number; relation: string; kind: string }[],
    }
  }
  const cx = 320, cy = 225
  const center = sg.nodes.find(n => n.id === sg.focus) ?? sg.nodes[0]!
  const others = sg.nodes.filter(n => n.id !== center.id)
  const primaryOuter = others.filter(n => n.type === '食材' || n.type === '小众食材' || n.type === '长尾食材' || n.type === '中心食材')
  const tagOuter = others.filter(n => n.type === '营养标签' || n.type === '营养属性')
  const miscOuter = others.filter(n => !primaryOuter.includes(n) && !tagOuter.includes(n))
  const ordered = [...primaryOuter, ...miscOuter, ...tagOuter]

  const pos = new Map<string, { x: number; y: number }>()
  pos.set(center.id, { x: cx, y: cy })

  const total = ordered.length
  const startAngle = -Math.PI * 0.78
  ordered.forEach((n, idx) => {
    const angle = startAngle + (2 * Math.PI * idx) / Math.max(1, total)
    const rx = total > 10 ? (idx % 2 === 0 ? 202 : 156) : 194
    const ry = total > 10 ? (idx % 2 === 0 ? 170 : 132) : 158
    pos.set(n.id, {
      x: Math.round(cx + rx * Math.cos(angle)),
      y: Math.round(cy + ry * Math.sin(angle)),
    })
  })

  const laidNodes = sg.nodes.map(n => {
    const p = pos.get(n.id) ?? { x: cx, y: cy }
    const labelLen = Math.min(n.label.length, 10)
    const w = (n.type === '食谱' || n.type === '中心食材') ? Math.max(96, labelLen * 13 + 22) : Math.max(68, labelLen * 10.5 + 18)
    const x = Math.max(Math.ceil(w / 2) + 12, Math.min(640 - Math.ceil(w / 2) - 12, p.x))
    const y = Math.max(24, Math.min(426, p.y))
    return { ...n, x, y, w }
  })
  const map = new Map(laidNodes.map(n => [n.id, n]))
  const laidEdges = sg.edges.map(e => {
    const a = map.get(e.source)
    const b = map.get(e.target)
    if (!a || !b) return null
    return {
      id: e.id, x1: a.x, y1: a.y, x2: b.x, y2: b.y,
      mx: Math.round(a.x * 0.44 + b.x * 0.56),
      my: Math.round(a.y * 0.44 + b.y * 0.56) - 4,
      relation: e.relation, kind: e.kind,
    }
  }).filter((e): e is NonNullable<typeof e> => e !== null)

  return { nodes: laidNodes, edges: laidEdges }
})

const convergenceChart = computed(() => {
  const pts = result.value?.task_b?.tgo_iqd.convergence ?? []
  if (pts.length < 2) return null
  const W = 520, H = 166, padL = 42, padR = 18, padT = 16, padB = 26
  const plotW = W - padL - padR
  const plotH = H - padT - padB
  const maxVal = Math.max(15, ...pts.map(p => Math.max(p.max_dev, p.mare)))
  const yMax = Math.ceil(maxVal / 10) * 10
  const xOf = (i: number) => padL + (i / Math.max(1, pts.length - 1)) * plotW
  const yOf = (v: number) => padT + plotH - (Math.min(yMax, Math.max(0, v)) / yMax) * plotH
  const maxPath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(p.max_dev).toFixed(1)}`).join(' ')
  const marePath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(p.mare).toFixed(1)}`).join(' ')
  const tolY = yOf(5)
  const yTicks = [0, 5, Math.round(yMax / 2), yMax]
  const last = pts[pts.length - 1]!
  return {
    W, H, padL, padR, padT, padB, tolY, maxPath, marePath, yTicks,
    yTickPos: yTicks.map(v => ({ v, y: yOf(v) })),
    dots: [
      { x: xOf(0), y: yOf(pts[0]!.max_dev), label: `初始 ${pts[0]!.max_dev}%` },
      { x: xOf(1), y: yOf(pts[1]!.max_dev), label: `阶段一 ${pts[1]!.max_dev}%` },
      { x: xOf(pts.length - 1), y: yOf(last.max_dev), label: `最终 ${last.max_dev}%` },
    ],
    totalSteps: pts.length - 2,
  }
})

function nodeFill(type: string): string {
  if (type === '食谱' || type === '中心食材') return '#0f6ea3'
  if (type === '小众食材' || type === '长尾食材') return '#d97324'
  if (type === '食材') return '#1688c0'
  if (type === '营养标签') return '#2e7d6b'
  if (type === '营养属性') return '#5c6bc0'
  return '#3b8d99'
}

function initStep4State(res: RecipeQaPredictResult): void {
  for (const k of Object.keys(step4Grams)) delete step4Grams[k]
  step4Nutrition.value = null
  const tb = res.task_b
  if (!tb) return
  for (const ing of tb.tgo_iqd.ingredients) {
    step4Grams[ing.id] = Number(ing.grams.toFixed(1))
  }
  step4Nutrition.value = { ...tb.tgo_iqd.nutrition }
}

function resetTgoGrams(): void {
  if (!result.value) return
  initStep4State(result.value)
}

async function recalcCustomGrams(): Promise<void> {
  const tb = result.value?.task_b
  if (!tb || !result.value) return
  try {
    const parts = tb.tgo_iqd.ingredients.map(i => ({ id: i.id, grams: Math.max(5, Number(step4Grams[i.id] ?? i.grams)) }))
    const targets: Record<NutrientKey, number> = {
      energy_kcal: result.value.parsed.targets.energy_kcal ?? 525,
      protein_g: result.value.parsed.targets.protein_g ?? 24,
      fat_g: result.value.parsed.targets.fat_g ?? 20,
      carbs_g: result.value.parsed.targets.carbs_g ?? 60,
      fiber_g: result.value.parsed.targets.fiber_g ?? 10,
      sodium_mg: result.value.parsed.targets.sodium_mg ?? 400,
    }
    const assess = await api.diyAssess(parts, 1, targets, props.nutritionDataset)
    step4Nutrition.value = assess.nutrition
  } catch {
    /* keep existing */
  }
}

async function loadSavedTasks(): Promise<void> {
  try {
    savedTasks.value = await api.recipeQaTasks()
  } catch {
    /* ignore */
  }
}

async function persistTask(res: RecipeQaPredictResult, mode: 'task_a' | 'task_b'): Promise<void> {
  try {
    const answerPayload = mode === 'task_a'
      ? {
          recipe: res.matched_recipes[0]?.name ?? '',
          top_recipes: res.matched_recipes.slice(0, 3).map(r => ({
            name: r.name,
            score: r.score,
            ingredients: r.ingredients.map(p => ({ name: p.name, amount_g: p.grams })),
            nutrition: r.nutrition,
          })),
        }
      : {
          recipe: step4StructuredAnswer.value?.recipe ?? res.task_b?.generated_name ?? '定制营养食谱',
          ingredients: step4StructuredAnswer.value?.ingredients ?? [],
          nutrition: step4StructuredAnswer.value?.nutrition ?? res.task_b?.tgo_iqd.nutrition,
        }
    const recipeName = mode === 'task_a'
      ? (res.matched_recipes[0]?.name ?? '检索推荐食谱')
      : (res.task_b?.generated_name ?? '定制营养食谱')
    const saved = await api.saveRecipeQaTask({
      question: res.question,
      task_mode: mode,
      recipe_name: recipeName,
      summary_text: mode === 'task_a'
        ? `命中 Top-${Math.min(3, res.matched_recipes.length)} 现成食谱，首选「${recipeName}」`
        : `经两阶段贪心算法（TGO-IQD）生成「${recipeName}」，6 项营养均按区间约束验算`,
      answer: answerPayload,
    })
    savedTasks.value = [saved, ...savedTasks.value]
    currentSavedForRun.value = true
  } catch {
    /* ignore */
  }
}

async function runPredict(autoAdvanceStep4 = false): Promise<void> {
  const q = questionText.value.trim()
  if (!q) { error.value = '请先输入个性化饮食需求问题'; return }
  loading.value = true
  error.value = ''
  notice.value = ''
  currentSavedForRun.value = false
  try {
    const res = await api.recipeQaPredict(q, props.nutritionDataset)
    result.value = res
    selectedCandidateIndex.value = 0
    initStep4State(res)
    if (res.kg_hit) {
      activeStep.value = 2
      selectedGraphNode.value = res.subgraph.nodes[0] ?? null
      await persistTask(res, 'task_a')
      notice.value = `任务已创建并完成检索匹配：为您筛出 Top-${Math.min(3, res.matched_recipes.length)} 推荐食谱，已自动记入下方任务列表。`
    } else {
      selectedGraphNode.value = res.task_b?.ingredient_subgraph.nodes[0] ?? null
      if (autoAdvanceStep4) {
        activeStep.value = 4
        await persistTask(res, 'task_b')
      } else {
        activeStep.value = 3
      }
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '个性化食谱预测失败'
  } finally {
    loading.value = false
  }
}

async function enterStep4(): Promise<void> {
  if (!result.value) return
  activeStep.value = 4
  if (!currentSavedForRun.value) {
    await persistTask(result.value, 'task_b')
    notice.value = `四步流程已全部完成：两阶段贪心算法生成了「${result.value.task_b?.generated_name || '定制食谱'}」，结果已保存至下方食谱推荐任务列表。`
  }
}

function applyPreset(preset: ScenarioPreset): void {
  activePresetId.value = preset.id
  questionText.value = preset.question
  void runPredict(false)
}

function selectCandidate(idx: number): void {
  selectedCandidateIndex.value = idx
  const recipe = top3Recipes.value[idx]
  const sg = (recipe && result.value?.subgraphs?.[recipe.id]) ?? result.value?.subgraph
  selectedGraphNode.value = sg?.nodes[0] ?? null
}

function goToStep(step: 1 | 2 | 3 | 4): void {
  if (step === 1) { activeStep.value = 1; return }
  if (!result.value) return
  if (step === 2 && result.value.kg_hit) activeStep.value = 2
  else if (step === 3 && !result.value.kg_hit) activeStep.value = 3
  else if (step === 4 && result.value.task_b) { void enterStep4() }
}

function stepState(step: 1 | 2 | 3 | 4): 'active' | 'done' | 'idle' {
  if (activeStep.value === step) return 'active'
  if (step < activeStep.value) return 'done'
  return 'idle'
}

// Task list selection, expand, and batch export
const allTasksSelected = computed(() =>
  savedTasks.value.length > 0 && savedTasks.value.every(t => selectedTaskIds.value.includes(t.id)),
)

function toggleAllTasks(checked: boolean): void {
  selectedTaskIds.value = checked ? savedTasks.value.map(t => t.id) : []
}

function toggleTaskCheck(id: number, checked: boolean): void {
  if (checked) {
    if (!selectedTaskIds.value.includes(id)) selectedTaskIds.value = [...selectedTaskIds.value, id]
  } else {
    selectedTaskIds.value = selectedTaskIds.value.filter(x => x !== id)
  }
}

function toggleExpandTask(id: number): void {
  if (expandedTaskIds.value.includes(id)) expandedTaskIds.value = expandedTaskIds.value.filter(x => x !== id)
  else expandedTaskIds.value = [...expandedTaskIds.value, id]
}

function exportSelected(format: 'json' | 'csv'): void {
  const picked = savedTasks.value.filter(t => selectedTaskIds.value.includes(t.id))
  if (!picked.length) {
    error.value = '请先在下方任务列表中勾选至少一条要导出的食谱答案。'
    return
  }
  error.value = ''
  if (format === 'json') {
    const payload = picked.map(t => ({
      task_id: t.id,
      question: t.question,
      task_mode: t.task_mode,
      recipe_name: t.recipe_name,
      created_at: t.created_at,
      answer: t.answer,
    }))
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `个性化食谱推荐答案_批量导出_${picked.length}条.json`
    a.click()
    URL.revokeObjectURL(url)
    notice.value = `已将勾选的 ${picked.length} 条问题答案批量导出为 JSON 文件。`
  } else {
    const header = '任务编号,用户问题,任务路径,推荐食谱,食材与克重,能量(kcal),蛋白质(g),脂肪(g),碳水(g),膳食纤维(g),钠(mg),完成时间'
    const esc = (s: string) => `"${String(s || '').replace(/"/g, '""')}"`
    const lines = picked.map(t => {
      const top = t.answer.top_recipes?.[0]
      const ings = (t.answer.ingredients ?? top?.ingredients ?? []).map(i => `${i.name} ${i.amount_g}g`).join('；')
      const n = t.answer.nutrition ?? top?.nutrition
      return [
        t.id,
        esc(t.question),
        t.task_mode === 'task_a' ? 'Task A 检索命中' : 'Task B 两阶段贪心生成',
        esc(t.recipe_name),
        esc(ings),
        n ? fmt(n.energy_kcal) : '',
        n ? fmt(n.protein_g) : '',
        n ? fmt(n.fat_g) : '',
        n ? fmt(n.carbs_g) : '',
        n ? fmt(n.fiber_g) : '',
        n ? fmt(n.sodium_mg) : '',
        t.created_at.replace('T', ' ').slice(0, 19),
      ].join(',')
    })
    const blob = new Blob(['\uFEFF' + [header, ...lines].join('\n')], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `个性化食谱推荐答案_批量导出_${picked.length}条.csv`
    a.click()
    URL.revokeObjectURL(url)
    notice.value = `已将勾选的 ${picked.length} 条问题答案批量导出为 CSV 文件。`
  }
}

async function removeSelectedTasks(): Promise<void> {
  if (!selectedTaskIds.value.length) return
  try {
    savedTasks.value = await api.deleteRecipeQaTasks(selectedTaskIds.value)
    selectedTaskIds.value = []
    notice.value = '已删除选中的历史食谱推荐任务。'
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '删除任务失败'
  }
}

watch(() => props.seedPair, (seed) => {
  if (seed?.first && seed?.second) {
    questionText.value = `推荐一份能量 450–560 kcal、蛋白质 25–45 g、脂肪 10–20 g、碳水 45–65 g、膳食纤维 5–10 g、钠 ≤ 450 mg、包含${seed.first}和${seed.second}的营养食谱。`
    void runPredict(false)
  }
}, { deep: true })

onMounted(async () => {
  await loadSavedTasks()
  void runPredict(false)
})
</script>

<template>
  <div class="rp-page">
    <header class="rp-header">
      <div>
        <p class="rp-eyebrow">PERSONALIZED RECIPE PREDICTION · TASK A &amp; TASK B</p>
        <h2>个性化食谱推荐</h2>
        <p>输入带区间营养目标的饮食需求，在一个四步流程内完成营养知识图谱检索（Task A）与两阶段贪心克重生成（Task B），并沉淀为可批量导出的任务记录。</p>
      </div>
    </header>

    <!-- 1) 常驻用户问题输入框（4 个步骤全程固定显示，永不消失；营养目标均用区间表示） -->
    <section class="rp-question-bar">
      <div class="rp-q-row">
        <input
          v-model="questionText"
          class="rp-q-input"
          placeholder="请输入带区间营养目标的饮食需求（例如：能量 500–550 kcal、蛋白质 22–26 g、脂肪 18–22 g、碳水 55–65 g、膳食纤维 8–12 g、钠 ≤ 400 mg…）"
          aria-label="个性化饮食需求问题"
          @keyup.enter="runPredict(false)"
        >
        <button class="rp-primary" type="button" :disabled="loading" @click="runPredict(false)">
          {{ loading ? '正在推荐…' : '推荐食谱' }}
        </button>
      </div>
      <div class="rp-presets">
        <span>区间需求示例：</span>
        <button
          v-for="p in presets"
          :key="p.id"
          type="button"
          class="rp-preset-chip"
          :class="{ active: activePresetId === p.id, taskb: p.kind === 'task_b' }"
          @click="applyPreset(p)"
        >
          <em>{{ p.badge }}</em>{{ p.label }}
        </button>
      </div>
      <div v-if="result && parsedIntervalSummary.length" class="rp-parsed-strip">
        <b>已识别区间营养目标：</b>
        <span v-for="item in parsedIntervalSummary" :key="item.key">{{ item.label }} {{ item.value }}</span>
        <span v-if="result.parsed.likes_names.length" class="like-pill">偏好：{{ result.parsed.likes_names.join('、') }}</span>
        <span v-if="result.parsed.dislikes_names.length" class="dislike-pill">忌口：{{ result.parsed.dislikes_names.join('、') }}</span>
      </div>
    </section>

    <!-- 2) 顶部 4 步执行步骤条（保留原有 4 步样式，执行完成后该步骤选项卡变为灰色） -->
    <nav class="rp-stepper" aria-label="个性化食谱推荐执行步骤">
      <button type="button" class="rp-step-tab" :class="stepState(1)" @click="goToStep(1)">
        <span class="rp-step-num">01</span>
        <div>
          <strong>输入饮食需求</strong>
          <small>{{ stepState(1) === 'done' ? '已完成 · 已解析区间目标' : '录入自然语言与营养区间' }}</small>
        </div>
      </button>
      <button type="button" class="rp-step-tab" :class="stepState(2)" @click="goToStep(2)">
        <span class="rp-step-num">02</span>
        <div>
          <strong>食谱检索匹配</strong>
          <small>{{ stepState(2) === 'done' ? '已完成 · 未命中转入定制' : 'Top-3 推荐与匹配依据子图' }}</small>
        </div>
      </button>
      <button type="button" class="rp-step-tab" :class="stepState(3)" @click="goToStep(3)">
        <span class="rp-step-num">03</span>
        <div>
          <strong>未找到现成食谱</strong>
          <small>{{ stepState(3) === 'done' ? '已完成 · 已转入两阶段生成' : '差距分析与定制引导' }}</small>
        </div>
      </button>
      <button type="button" class="rp-step-tab" :class="stepState(4)" @click="goToStep(4)">
        <span class="rp-step-num">04</span>
        <div>
          <strong>调整克重并生成</strong>
          <small>{{ stepState(4) === 'active' ? '两阶段贪心算法（TGO-IQD）' : '食材克重与六维营养达标' }}</small>
        </div>
      </button>
    </nav>

    <p v-if="error" class="rp-alert err" role="alert">{{ error }}</p>
    <p v-if="notice" class="rp-alert ok" role="status">{{ notice }}</p>

    <!-- ==================== 步骤 02：食谱检索匹配（Top-3 + 点击查看右侧匹配依据子图） ==================== -->
    <section v-if="activeStep === 2 && result && result.kg_hit" class="rp-step2-grid">
      <article class="rp-card">
        <div class="rp-card-head">
          <div>
            <span class="rp-pill-ok">✓ Task A · 现成食谱检索命中（Top-{{ top3Recipes.length }}）</span>
            <h3>推荐食谱（Top 3）与营养核验</h3>
          </div>
          <small>点击下方任意候选食谱，右侧实时切换对应的匹配依据子图</small>
        </div>

        <!-- Top 3 可点击候选食谱按钮 -->
        <div class="rp-top3-list">
          <button
            v-for="(rec, idx) in top3Recipes"
            :key="rec.id"
            type="button"
            class="rp-top3-item"
            :class="{ active: selectedCandidateIndex === idx }"
            @click="selectCandidate(idx)"
          >
            <div class="rp-top3-head">
              <span class="rp-rank-badge">Top {{ idx + 1 }}</span>
              <strong>{{ rec.name }}</strong>
              <em class="rp-score-badge">综合匹配 {{ rec.score.toFixed(2) }}</em>
            </div>
            <p class="rp-top3-ings">
              食材：{{ rec.ingredients.map(i => `${i.name} ${i.grams}g`).join(' · ') }}
            </p>
            <div class="rp-top3-nutri">
              <span>能量 {{ fmt(rec.nutrition.energy_kcal) }} kcal</span>
              <span>蛋白 {{ fmt(rec.nutrition.protein_g) }} g</span>
              <span>脂肪 {{ fmt(rec.nutrition.fat_g) }} g</span>
              <span>碳水 {{ fmt(rec.nutrition.carbs_g) }} g</span>
              <span>纤维 {{ fmt(rec.nutrition.fiber_g) }} g</span>
              <span>钠 {{ fmt(rec.nutrition.sodium_mg) }} mg</span>
            </div>
          </button>
        </div>

        <div v-if="activeRecipe" class="rp-detail-table-wrap">
          <h4>当前选中食谱「{{ activeRecipe.name }}」六维营养核验</h4>
          <table class="rp-table">
            <thead><tr><th>营养指标</th><th>单份实际值</th><th>用户区间目标</th></tr></thead>
            <tbody>
              <tr v-for="k in keys" :key="k">
                <td>{{ nutrientNames[k] }}</td>
                <td class="rp-num"><b>{{ fmt(activeRecipe.nutrition[k]) }}</b></td>
                <td>{{ result.parsed.constraints?.[k]?.label || (result.parsed.targets[k] != null ? fmt(result.parsed.targets[k]) : '无硬性限制') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </article>

      <!-- 右侧：匹配依据（营养知识图谱子图 + 检索查询 + 节点详情） -->
      <article class="rp-card">
        <div class="rp-card-head">
          <div>
            <span class="rp-pill-sub">MATCHING EVIDENCE SUBGRAPH</span>
            <h3>匹配依据：食谱营养关系子图</h3>
          </div>
          <small>点击子图任意节点核查详细属性</small>
        </div>

        <svg class="rp-graph-svg" viewBox="0 0 640 450" role="img" aria-label="食谱匹配依据子图">
          <g v-for="edge in graphLayout.edges" :key="edge.id">
            <line
              :x1="edge.x1" :y1="edge.y1" :x2="edge.x2" :y2="edge.y2"
              :stroke="edge.kind === 'inferred' ? '#d97324' : '#8ec1df'"
              :stroke-dasharray="edge.kind === 'inferred' ? '5 4' : undefined"
              stroke-width="1.6"
            />
            <rect :x="edge.mx - 34" :y="edge.my - 9" width="68" height="17" rx="8" fill="#ffffff" stroke="#d4e6f1" />
            <text :x="edge.mx" :y="edge.my + 3" text-anchor="middle" class="rp-edge-txt">{{ edge.relation }}</text>
          </g>
          <g
            v-for="node in graphLayout.nodes"
            :key="node.id"
            class="rp-gnode"
            @click="selectedGraphNode = node"
          >
            <rect
              :x="node.x - node.w / 2"
              :y="node.y - 17"
              :width="node.w"
              height="34"
              rx="10"
              :fill="nodeFill(node.type)"
              :stroke="selectedGraphNode?.id === node.id ? '#000000' : '#ffffff'"
              :stroke-width="selectedGraphNode?.id === node.id ? 2.5 : 1.5"
            />
            <text :x="node.x" :y="node.y + 4" text-anchor="middle" class="rp-node-txt">{{ node.label }}</text>
          </g>
        </svg>

        <div v-if="selectedGraphNode" class="rp-node-detail">
          <strong>节点详情：{{ selectedGraphNode.label }}（{{ selectedGraphNode.type }}）</strong>
          <div class="rp-node-attrs">
            <span v-for="(val, key) in selectedGraphNode.attrs" :key="key">{{ key }}：{{ val }}</span>
          </div>
        </div>

        <details v-if="result.sparql_query" class="rp-sparql-box">
          <summary>查看营养知识图谱检索语句（SPARQL / Cypher 逻辑）</summary>
          <pre>{{ result.sparql_query }}</pre>
        </details>
      </article>
    </section>

    <!-- ==================== 步骤 03：未找到现成食谱（差距分析与引导进入两阶段贪心算法） ==================== -->
    <section v-else-if="activeStep === 3 && result && !result.kg_hit" class="rp-card rp-step3-card">
      <div class="rp-miss-banner">
        <span class="rp-miss-icon">!</span>
        <div>
          <h3>现有食谱库中没有完全符合全部区间条件的现成食谱</h3>
          <p>系统已完成营养知识图谱检索（01、02 步已执行完毕），未找到同时满足全部六维严格营养区间与偏好/忌口条件的现成食谱，现可转入步骤 04 启动两阶段贪心算法（TGO-IQD）自动计算食材克重并生成新食谱。</p>
        </div>
      </div>

      <div class="rp-step3-cols">
        <div class="rp-box">
          <h4>未命中差距原因说明</h4>
          <ul>
            <li v-for="(reason, idx) in result.miss_reasons" :key="idx">{{ reason }}</li>
          </ul>
          <p v-if="result.task_b" class="rp-box-note">
            已基于偏好食材「{{ result.task_b.root_ingredient }}」在 2 跳营养知识图谱中筛出 {{ result.task_b.ingredient_names.length }} 种协同食材：<b>{{ result.task_b.ingredient_names.join('、') }}</b>。
          </p>
        </div>

        <div v-if="result.closest_recipe" class="rp-box">
          <h4>最接近的参考基础食谱</h4>
          <p><strong>{{ result.closest_recipe.name }}</strong>（综合参考分 {{ result.closest_recipe.score.toFixed(2) }}）</p>
          <p>食材配比：{{ result.closest_recipe.ingredients.map(i => `${i.name} ${i.grams}g`).join(' · ') }}</p>
          <p class="rp-nutri-inline">
            能量 {{ fmt(result.closest_recipe.nutrition.energy_kcal) }} kcal · 蛋白 {{ fmt(result.closest_recipe.nutrition.protein_g) }} g ·
            脂肪 {{ fmt(result.closest_recipe.nutrition.fat_g) }} g · 碳水 {{ fmt(result.closest_recipe.nutrition.carbs_g) }} g ·
            纤维 {{ fmt(result.closest_recipe.nutrition.fiber_g) }} g · 钠 {{ fmt(result.closest_recipe.nutrition.sodium_mg) }} mg
          </p>
        </div>
      </div>

      <div class="rp-step3-foot">
        <button class="rp-light-btn" type="button" @click="activeStep = 1">← 修改饮食需求</button>
        <button class="rp-primary" type="button" @click="enterStep4">进入 04 两阶段贪心算法调整克重并生成新食谱 →</button>
      </div>
    </section>

    <!-- ==================== 步骤 04：调整克重并生成（纯算法 TGO-IQD，完全无 LLM，对标论文 Task B） ==================== -->
    <section v-else-if="activeStep === 4 && result?.task_b" class="rp-step4-grid">
      <!-- 左侧：食材选择、克重滑块与两阶段贪心算法（TGO-IQD）收敛过程 -->
      <article class="rp-card">
        <div class="rp-card-head">
          <div>
            <span class="rp-pill-algo">TASK B · 两阶段贪心优化算法（TGO-IQD · 纯算法无 LLM）</span>
            <h3>食材克重调节与算法优化过程</h3>
          </div>
          <button class="rp-light-btn" type="button" @click="resetTgoGrams">恢复 TGO-IQD 最优克重</button>
        </div>

        <div class="rp-algo-summary">
          <div><span>生成食谱</span><strong>{{ result.task_b.generated_name }}</strong></div>
          <div><span>协同食材数</span><strong>{{ step4Ingredients.length }} 种</strong></div>
          <div><span>阶段一能量缩放</span><strong>× {{ result.task_b.tgo_iqd.phase1?.scale_factor.toFixed(2) ?? '1.00' }}</strong></div>
          <div><span>阶段二迭代轮次</span><strong>{{ result.task_b.tgo_iqd.iterations }} 轮（偏差 {{ (result.task_b.tgo_iqd.max_deviation * 100).toFixed(1) }}%）</strong></div>
        </div>

        <!-- 食材克重滑块 -->
        <div class="rp-sliders">
          <h4>食材克重精调（克重决定六维营养含量）</h4>
          <div v-for="ing in step4Ingredients" :key="ing.id" class="rp-slider-row">
            <div class="rp-slider-name">
              <strong>{{ ing.name }}</strong>
              <small v-if="ing.tags?.length">{{ ing.tags.slice(0, 2).join(' · ') }}</small>
            </div>
            <input
              v-model.number="step4Grams[ing.id]"
              type="range"
              min="5"
              max="320"
              step="1"
              @change="recalcCustomGrams"
            >
            <span class="rp-gram-val">{{ (step4Grams[ing.id] ?? ing.grams).toFixed(1) }} g</span>
          </div>
        </div>

        <!-- 两阶段贪心收敛曲线 -->
        <div v-if="convergenceChart" class="rp-conv-box">
          <div class="rp-conv-head">
            <strong>TGO-IQD 偏差收敛曲线（阶段一等比缩放 → 阶段二贪心迭代）</strong>
            <span>绿色虚线：±5% 目标容差线</span>
          </div>
          <svg :viewBox="`0 0 ${convergenceChart.W} ${convergenceChart.H}`" class="rp-conv-svg">
            <g v-for="t in convergenceChart.yTickPos" :key="t.v">
              <line :x1="convergenceChart.padL" :x2="convergenceChart.W - convergenceChart.padR" :y1="t.y" :y2="t.y" stroke="#e4eef4" />
              <text :x="convergenceChart.padL - 6" :y="t.y + 4" text-anchor="end" class="rp-axis-txt">{{ t.v }}%</text>
            </g>
            <line :x1="convergenceChart.padL" :x2="convergenceChart.W - convergenceChart.padR" :y1="convergenceChart.tolY" :y2="convergenceChart.tolY" stroke="#189a6a" stroke-dasharray="5 3" stroke-width="1.4" />
            <path :d="convergenceChart.maxPath" fill="none" stroke="#1688c0" stroke-width="2.4" />
            <path :d="convergenceChart.marePath" fill="none" stroke="#0f6ea3" stroke-dasharray="4 3" stroke-width="1.8" />
            <g v-for="(d, idx) in convergenceChart.dots" :key="idx">
              <circle :cx="d.x" :cy="d.y" r="4" fill="#1688c0" />
              <text :x="Math.min(convergenceChart.W - 56, Math.max(54, d.x))" :y="Math.max(14, d.y - 8)" text-anchor="middle" class="rp-dot-txt">{{ d.label }}</text>
            </g>
          </svg>
        </div>
      </article>

      <!-- 右侧：结构化生成结果（哪些食材 + 精确克重 + 六维营养目标对照 + 标准结构化 Answer） -->
      <article class="rp-card">
        <div class="rp-card-head">
          <div>
            <span class="rp-pill-ok">✓ 定制食谱结构化输出（食材克重与六维营养对照）</span>
            <h3>{{ result.task_b.generated_name }}</h3>
          </div>
        </div>

        <div>
          <h4 class="rp-subh">1. 食材清单与各阶段调节克重（g）</h4>
          <table class="rp-table">
            <thead>
              <tr><th>食材名称</th><th>高营养标签</th><th>初始克重</th><th>阶段一缩放</th><th>最终克重 (g)</th></tr>
            </thead>
            <tbody>
              <tr v-for="ing in step4Ingredients" :key="ing.id">
                <td><strong>{{ ing.name }}</strong></td>
                <td>{{ ing.tags?.slice(0, 2).join('、') || '协同食材' }}</td>
                <td class="rp-num">{{ fmt(ing.init_grams) }} g</td>
                <td class="rp-num">{{ fmt(ing.phase1_grams) }} g</td>
                <td class="rp-num"><b class="rp-accent-num">{{ (step4Grams[ing.id] ?? ing.grams).toFixed(1) }} g</b></td>
              </tr>
            </tbody>
          </table>
        </div>

        <div>
          <h4 class="rp-subh">2. 六维营养目标区间与实际克重核算对照</h4>
          <table class="rp-table">
            <thead>
              <tr><th>营养维度</th><th>目标区间</th><th>实际核算值</th><th>偏差</th><th>状态</th></tr>
            </thead>
            <tbody>
              <tr v-for="chk in step4Checks" :key="chk.key">
                <td><strong>{{ chk.name }}</strong></td>
                <td>{{ chk.targetLabel }}</td>
                <td class="rp-num"><b>{{ fmt(chk.actual) }}</b></td>
                <td class="rp-num">{{ chk.devPct === 0 ? '区间内' : `${chk.devPct > 0 ? '+' : ''}${chk.devPct.toFixed(1)}%` }}</td>
                <td><span class="rp-chk-pill" :class="chk.passed ? 'pass' : 'warn'">{{ chk.passed ? '达标' : '近似' }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="step4StructuredAnswer" class="rp-json-ans">
          <h4 class="rp-subh">3. 结构化食谱答案（支持在下方任务列表批量导出）</h4>
          <pre>{{ JSON.stringify(step4StructuredAnswer, null, 2) }}</pre>
        </div>
      </article>
    </section>

    <!-- ==================== 任务化持久化列表：展开查看结果 + 勾选多条批量导出答案 ==================== -->
    <section class="rp-card rp-tasks-card">
      <div class="rp-card-head">
        <div>
          <span class="rp-pill-sub">RECIPE RECOMMENDATION TASKS · 批量保存与导出</span>
          <h3>食谱推荐任务列表（共 {{ savedTasks.length }} 条）</h3>
          <small>每次点击“推荐食谱”完成流程后自动生成一条任务记录，可展开核查每道问题的完整答案，并勾选多项批量导出。</small>
        </div>
        <div class="rp-task-actions">
          <label class="rp-check-all">
            <input type="checkbox" :checked="allTasksSelected" @change="toggleAllTasks(($event.target as HTMLInputElement).checked)">
            <span>全选（已选 {{ selectedTaskIds.length }} 项）</span>
          </label>
          <button class="rp-primary-sm" type="button" :disabled="!selectedTaskIds.length" @click="exportSelected('json')">
            导出选中答案（JSON）
          </button>
          <button class="rp-light-btn" type="button" :disabled="!selectedTaskIds.length" @click="exportSelected('csv')">
            导出选中答案（CSV）
          </button>
          <button class="rp-del-sm" type="button" :disabled="!selectedTaskIds.length" @click="removeSelectedTasks">
            删除选中
          </button>
        </div>
      </div>

      <div v-if="!savedTasks.length" class="rp-empty-tasks">暂无已保存的食谱推荐任务，请在上方输入饮食需求并点击“推荐食谱”。</div>
      <div v-else class="rp-task-list">
        <div v-for="task in savedTasks" :key="task.id" class="rp-task-row" :class="{ checked: selectedTaskIds.includes(task.id) }">
          <div class="rp-task-main">
            <input
              type="checkbox"
              :aria-label="'选择任务 ' + task.id"
              :checked="selectedTaskIds.includes(task.id)"
              @change="toggleTaskCheck(task.id, ($event.target as HTMLInputElement).checked)"
            >
            <span class="rp-task-id">任务 {{ task.id }}</span>
            <span class="rp-mode-tag" :class="task.task_mode">{{ task.task_mode === 'task_a' ? 'Task A 检索命中' : 'Task B 贪心生成' }}</span>
            <div class="rp-task-q">
              <strong>{{ task.recipe_name }}</strong>
              <p>{{ task.question }}</p>
            </div>
            <span class="rp-task-time">{{ task.created_at.replace('T', ' ').slice(0, 16) }}</span>
            <button type="button" class="rp-expand-btn" @click="toggleExpandTask(task.id)">
              {{ expandedTaskIds.includes(task.id) ? '收起结果 ▲' : '展开结果 ▼' }}
            </button>
          </div>

          <div v-if="expandedTaskIds.includes(task.id)" class="rp-task-detail">
            <p class="rp-task-summary">{{ task.summary_text }}</p>
            <div v-if="task.answer.top_recipes?.length" class="rp-task-top3">
              <div v-for="(tr, idx) in task.answer.top_recipes" :key="idx" class="rp-mini-rec">
                <b>Top {{ idx + 1 }} · {{ tr.name }}（匹配分 {{ tr.score.toFixed(2) }}）</b>
                <span>食材：{{ tr.ingredients.map(i => `${i.name} ${i.amount_g}g`).join('、') }}</span>
                <span>营养：{{ fmt(tr.nutrition.energy_kcal) }} kcal · 蛋白 {{ fmt(tr.nutrition.protein_g) }} g · 脂肪 {{ fmt(tr.nutrition.fat_g) }} g · 碳水 {{ fmt(tr.nutrition.carbs_g) }} g · 纤维 {{ fmt(tr.nutrition.fiber_g) }} g · 钠 {{ fmt(tr.nutrition.sodium_mg) }} mg</span>
              </div>
            </div>
            <div v-else-if="task.answer.ingredients?.length" class="rp-mini-rec">
              <b>定制食谱：{{ task.answer.recipe || task.recipe_name }}</b>
              <span>食材与克重：{{ task.answer.ingredients.map(i => `${i.name} ${i.amount_g}g`).join('、') }}</span>
              <span v-if="task.answer.nutrition">
                六维营养：{{ fmt(task.answer.nutrition.energy_kcal) }} kcal · 蛋白 {{ fmt(task.answer.nutrition.protein_g) }} g ·
                脂肪 {{ fmt(task.answer.nutrition.fat_g) }} g · 碳水 {{ fmt(task.answer.nutrition.carbs_g) }} g ·
                纤维 {{ fmt(task.answer.nutrition.fiber_g) }} g · 钠 {{ fmt(task.answer.nutrition.sodium_mg) }} mg
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.rp-page{display:grid;gap:16px;color:#111827}
.rp-eyebrow{margin:0;font-size:11px;font-weight:800;letter-spacing:.16em;color:#1688c0}
.rp-header h2{margin:5px 0 6px;font-size:26px;color:#163b53}
.rp-header p{margin:0;font-size:13.5px;color:#1f2937}
.rp-question-bar{background:#fff;border:1px solid #cce3f2;border-radius:16px;padding:16px 18px;display:grid;gap:10px;box-shadow:0 8px 24px #1844610a}
.rp-q-row{display:flex;gap:10px;align-items:center}
.rp-q-input{flex:1;padding:11px 14px;border:1.5px solid #b9d9ec;border-radius:10px;font-size:13.5px;color:#000000;background:#fff;outline:none}
.rp-q-input:focus{border-color:#1688c0;box-shadow:0 0 0 3px #1688c01a}
.rp-primary{border:0;border-radius:10px;background:#1688c0;color:#fff;padding:11px 22px;font-size:13.5px;font-weight:700;cursor:pointer;white-space:nowrap}
.rp-primary:hover:not(:disabled){background:#0d75a8}
.rp-primary:disabled{opacity:.55;cursor:not-allowed}
.rp-primary-sm{border:0;border-radius:9px;background:#1688c0;color:#fff;padding:8px 13px;font-size:12.5px;font-weight:700;cursor:pointer}
.rp-primary-sm:disabled{opacity:.45;cursor:not-allowed}
.rp-light-btn{border:1px solid #c9dfed;border-radius:9px;background:#fff;color:#0f6ea3;padding:8px 13px;font-size:12.5px;font-weight:700;cursor:pointer}
.rp-light-btn:hover:not(:disabled){background:#eef7fc}
.rp-light-btn:disabled{opacity:.45;cursor:not-allowed}
.rp-del-sm{border:1px solid #f2c4c4;border-radius:9px;background:#fdf0f0;color:#b93131;padding:8px 12px;font-size:12.5px;font-weight:700;cursor:pointer}
.rp-del-sm:disabled{opacity:.45;cursor:not-allowed}
.rp-presets{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12.5px;color:#111827}
.rp-presets span{font-weight:700}
.rp-preset-chip{display:inline-flex;align-items:center;gap:6px;padding:5px 11px;border-radius:999px;border:1px solid #cde2f0;background:#f7fbfe;color:#111827;font-size:12px;font-weight:600;cursor:pointer}
.rp-preset-chip em{font-style:normal;padding:1px 6px;border-radius:999px;background:#e3f3fc;color:#0f6ea3;font-size:11px;font-weight:700}
.rp-preset-chip.taskb em{background:#fef3e2;color:#b45309}
.rp-preset-chip.active{border-color:#1688c0;background:#eaf5fc}
.rp-parsed-strip{display:flex;align-items:center;gap:7px;flex-wrap:wrap;padding:8px 11px;border-radius:10px;background:#f4fafe;border:1px solid #d5e9f5;font-size:12px;color:#111827}
.rp-parsed-strip b{color:#0f5d87}
.rp-parsed-strip span{padding:2px 8px;border-radius:999px;background:#fff;border:1px solid #cde3f0;font-weight:700;color:#000000}
.rp-parsed-strip span.like-pill{background:#e7f6ef;border-color:#b8e3cd;color:#0f6b47}
.rp-parsed-strip span.dislike-pill{background:#fdeeee;border-color:#f3c8c8;color:#a53030}
/* 4 步步骤条：当前步高亮蓝，已完成步变为灰色 */
.rp-stepper{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.rp-step-tab{display:flex;align-items:center;gap:11px;padding:12px 14px;border-radius:13px;border:1.5px solid #d6e6f0;background:#fff;text-align:left;cursor:pointer;transition:all .15s}
.rp-step-num{width:30px;height:30px;border-radius:9px;display:grid;place-items:center;background:#e6f3fa;color:#1688c0;font-size:12px;font-weight:800;flex:none}
.rp-step-tab strong{display:block;font-size:13.5px;color:#111827}
.rp-step-tab small{display:block;font-size:11.5px;color:#1f2937;margin-top:2px}
.rp-step-tab.active{border-color:#1688c0;background:#eaf5fc;box-shadow:0 6px 16px #1688c01c}
.rp-step-tab.active .rp-step-num{background:#1688c0;color:#fff}
.rp-step-tab.done{border-color:#cbd5e1;background:#eef1f5}
.rp-step-tab.done .rp-step-num{background:#94a3b8;color:#ffffff}
.rp-step-tab.done strong{color:#475569}
.rp-step-tab.done small{color:#64748b}
.rp-alert{margin:0;padding:10px 14px;border-radius:10px;font-size:13px;font-weight:600}
.rp-alert.ok{background:#e7f4fb;color:#0f5d87;border:1px solid #bce0f3}
.rp-alert.err{background:#fdeeee;color:#a53030;border:1px solid #f4c7c7}
.rp-step2-grid,.rp-step4-grid{display:grid;grid-template-columns:minmax(0,1.02fr) minmax(0,1fr);gap:16px;align-items:start}
.rp-card{background:#fff;border:1px solid #dde9f1;border-radius:16px;padding:20px;display:grid;gap:14px;box-shadow:0 8px 24px #1844610a;min-width:0}
.rp-card-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
.rp-card-head h3{margin:4px 0 2px;font-size:18px;color:#163b53}
.rp-card-head small{font-size:12px;color:#1f2937}
.rp-pill-ok{display:inline-block;padding:3px 10px;border-radius:999px;background:#e4f5ee;color:#0f6b47;font-size:11.5px;font-weight:800}
.rp-pill-sub{display:inline-block;font-size:11px;font-weight:800;color:#1688c0;letter-spacing:.08em}
.rp-pill-algo{display:inline-block;padding:3px 10px;border-radius:999px;background:#eaf4fc;color:#0f5d87;font-size:11.5px;font-weight:800}
.rp-top3-list{display:grid;gap:10px}
.rp-top3-item{text-align:left;padding:12px 14px;border-radius:12px;border:1.5px solid #d7e7f2;background:#fafdff;cursor:pointer;display:grid;gap:6px;transition:all .15s}
.rp-top3-item:hover{border-color:#7bc0e3}
.rp-top3-item.active{border-color:#1688c0;background:#ebf6fd;box-shadow:0 6px 16px #1688c01a}
.rp-top3-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.rp-rank-badge{padding:2px 8px;border-radius:999px;background:#1688c0;color:#fff;font-size:11px;font-weight:800}
.rp-top3-head strong{font-size:14.5px;color:#000000}
.rp-score-badge{margin-left:auto;font-style:normal;padding:2px 8px;border-radius:999px;background:#e4f4fb;color:#0f5d87;font-size:11.5px;font-weight:700}
.rp-top3-ings{margin:0;font-size:12.5px;color:#1f2937}
.rp-top3-nutri{display:flex;gap:8px;flex-wrap:wrap;font-size:11.5px;color:#000000;font-weight:700}
.rp-top3-nutri span{padding:2px 7px;border-radius:6px;background:#fff;border:1px solid #d5e6f1}
.rp-detail-table-wrap h4,.rp-subh{margin:0 0 8px;font-size:13.5px;color:#163b53}
.rp-table{width:100%;border-collapse:collapse;font-size:12.5px}
.rp-table th{background:#edf6fb;color:#000000;font-weight:800;padding:8px 9px;text-align:left;border-bottom:1px solid #cfe3f0}
.rp-table td{padding:8px 9px;border-bottom:1px solid #e6eff5;color:#111827}
.rp-num{font-variant-numeric:tabular-nums;color:#000000}
.rp-accent-num{color:#0f6ea3;font-size:13.5px}
.rp-graph-svg{width:100%;height:auto;min-height:360px;background:radial-gradient(circle at 50% 50%,#f8fcff,#eef6fb);border:1px solid #d5e8f4;border-radius:12px;display:block}
.rp-gnode{cursor:pointer}
.rp-node-txt{font-size:11.5px;font-weight:700;fill:#ffffff}
.rp-edge-txt{font-size:9.5px;font-weight:700;fill:#13557a}
.rp-node-detail{padding:10px 13px;border-radius:10px;background:#f4fafe;border:1px solid #cde4f2;font-size:12.5px}
.rp-node-detail strong{display:block;color:#000000;margin-bottom:5px}
.rp-node-attrs{display:flex;gap:8px;flex-wrap:wrap}
.rp-node-attrs span{padding:2px 8px;border-radius:6px;background:#fff;border:1px solid #d4e6f1;color:#111827;font-weight:600;font-size:11.5px}
.rp-sparql-box{border:1px solid #d7e8f3;border-radius:10px;padding:8px 12px;background:#f8fcff;font-size:12px}
.rp-sparql-box summary{cursor:pointer;font-weight:700;color:#0f5d87}
.rp-sparql-box pre{margin:8px 0 0;white-space:pre-wrap;word-break:break-word;font-size:11.5px;color:#111827;line-height:1.5}
.rp-step3-card{gap:16px}
.rp-miss-banner{display:flex;gap:14px;align-items:flex-start;padding:15px 17px;border-radius:12px;background:#fff8ec;border:1px solid #f4d29a}
.rp-miss-icon{width:34px;height:34px;border-radius:10px;background:#e08a1e;color:#fff;font-size:20px;font-weight:800;display:grid;place-items:center;flex:none}
.rp-miss-banner h3{margin:0 0 5px;font-size:16.5px;color:#7c4106}
.rp-miss-banner p{margin:0;font-size:13px;color:#1f2937;line-height:1.6}
.rp-step3-cols{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.rp-box{padding:14px 16px;border-radius:12px;background:#f7fbfe;border:1px solid #d5e8f4;display:grid;gap:7px;align-content:start}
.rp-box h4{margin:0;font-size:14px;color:#163b53}
.rp-box ul{margin:0;padding-left:18px;font-size:13px;color:#111827;line-height:1.6}
.rp-box p{margin:0;font-size:13px;color:#111827;line-height:1.55}
.rp-nutri-inline{font-size:12px !important;font-weight:600}
.rp-step3-foot{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.rp-algo-summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.rp-algo-summary>div{padding:10px 12px;border-radius:10px;background:#f4fafe;border:1px solid #cde4f2}
.rp-algo-summary span{display:block;font-size:11.5px;color:#1f2937;font-weight:600}
.rp-algo-summary strong{display:block;font-size:13.5px;color:#000000;margin-top:3px}
.rp-sliders{display:grid;gap:9px;padding:12px 14px;border-radius:12px;background:#f8fcff;border:1px solid #d5e8f4}
.rp-sliders h4{margin:0 0 2px;font-size:13.5px;color:#163b53}
.rp-slider-row{display:grid;grid-template-columns:135px 1fr 62px;align-items:center;gap:10px}
.rp-slider-name strong{display:block;font-size:13px;color:#000000}
.rp-slider-name small{display:block;font-size:11px;color:#1f2937}
.rp-slider-row input[type="range"]{width:100%;accent-color:#1688c0}
.rp-gram-val{text-align:right;font-size:13px;font-weight:800;color:#0f6ea3;font-variant-numeric:tabular-nums}
.rp-conv-box{padding:12px 14px;border-radius:12px;background:#f8fcff;border:1px solid #d5e8f4;display:grid;gap:8px}
.rp-conv-head{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px}
.rp-conv-head strong{color:#163b53}
.rp-conv-head span{color:#0f6b47;font-weight:700}
.rp-conv-svg{width:100%;height:auto;display:block;background:#fff;border:1px solid #e2eef5;border-radius:8px}
.rp-axis-txt{font-size:10px;fill:#000000;font-weight:700}
.rp-dot-txt{font-size:10px;fill:#0f5d87;font-weight:800}
.rp-chk-pill{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11.5px;font-weight:700}
.rp-chk-pill.pass{background:#e4f5ee;color:#0f6b47}
.rp-chk-pill.warn{background:#fef3e2;color:#b45309}
.rp-json-ans pre{margin:0;padding:11px 13px;border-radius:10px;background:#f4f9fd;border:1px solid #cde3f0;font-size:11.5px;color:#000000;white-space:pre-wrap;word-break:break-word;max-height:210px;overflow:auto;line-height:1.5}
.rp-task-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.rp-check-all{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:700;color:#111827;cursor:pointer}
.rp-check-all input,.rp-task-main input[type="checkbox"]{width:15px;height:15px;accent-color:#1688c0;cursor:pointer}
.rp-empty-tasks{text-align:center;padding:24px;color:#1f2937;font-size:13px}
.rp-task-list{display:grid;gap:10px}
.rp-task-row{border:1px solid #d5e6f1;border-radius:12px;background:#fafdff;overflow:hidden}
.rp-task-row.checked{border-color:#1688c0;background:#eff8fd}
.rp-task-main{display:flex;align-items:center;gap:10px;padding:11px 14px;flex-wrap:wrap}
.rp-task-id{font-size:12px;font-weight:800;color:#0f5d87;white-space:nowrap}
.rp-mode-tag{padding:2px 8px;border-radius:999px;font-size:11.5px;font-weight:700;white-space:nowrap}
.rp-mode-tag.task_a{background:#e4f5ee;color:#0f6b47}
.rp-mode-tag.task_b{background:#eaf4fc;color:#0f5d87}
.rp-task-q{flex:1;min-width:240px}
.rp-task-q strong{display:block;font-size:13.5px;color:#000000}
.rp-task-q p{margin:2px 0 0;font-size:12px;color:#1f2937}
.rp-task-time{font-size:12px;color:#1f2937;white-space:nowrap}
.rp-expand-btn{border:1px solid #c4deee;border-radius:8px;background:#fff;color:#0f6ea3;padding:5px 11px;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap}
.rp-expand-btn:hover{background:#eaf5fc}
.rp-task-detail{padding:12px 16px;border-top:1px solid #dcebf4;background:#fff;display:grid;gap:8px}
.rp-task-summary{margin:0;font-size:12.5px;font-weight:700;color:#0f5d87}
.rp-task-top3{display:grid;gap:8px}
.rp-mini-rec{padding:9px 12px;border-radius:9px;background:#f5fafe;border:1px solid #d5e8f4;display:grid;gap:4px;font-size:12px;color:#111827}
.rp-mini-rec b{color:#000000}
@media(max-width:960px){.rp-stepper,.rp-step2-grid,.rp-step4-grid,.rp-step3-cols,.rp-algo-summary{grid-template-columns:1fr}}
</style>

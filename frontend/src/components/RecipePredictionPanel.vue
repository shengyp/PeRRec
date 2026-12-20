<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api'
import type { IngredientRow, NutrientKey, RecipeQaPredictResult, Recommendation, SubgraphNode, Summary } from '../types'

const props = defineProps<{
  summary: Summary
  ingredients: IngredientRow[]
  nutritionDataset: 'current' | 'demo'
  seedPair?: { first: string; second: string; nonce: number } | null
}>()

const emit = defineEmits<{
  (event: 'open-ai-customize', payload: {
    question: string
    recipeId: string
    targets: Partial<Record<NutrientKey, number>>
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

interface ProfilePreset {
  id: string
  label: string
  desc: string
  tag: 'hit' | 'miss'
  targets: Partial<Record<NutrientKey, number>>
  likeNames: string[]
  dislikeNames: string[]
  nlText: string
}

const presets: ProfilePreset[] = [
  {
    id: 'balanced_tail',
    label: '高蛋白低钠 · 长尾偏好',
    desc: '550 kcal · 蛋白 35 g · 钠 ≤ 500 mg · 含豆腐/羽衣甘蓝',
    tag: 'hit',
    targets: { energy_kcal: 550, protein_g: 35, sodium_mg: 500 },
    likeNames: ['豆腐', '羽衣甘蓝'],
    dislikeNames: ['三文鱼'],
    nlText: '推荐一份约 550 kcal、蛋白质 35 g、低钠 500 mg、喜欢豆腐和羽衣甘蓝、不吃三文鱼的食谱',
  },
  {
    id: 'fat_loss',
    label: '减脂控卡午餐',
    desc: '480 kcal · 高蛋白 32 g · 低脂 15 g',
    tag: 'hit',
    targets: { energy_kcal: 480, protein_g: 32, fat_g: 15, sodium_mg: 450 },
    likeNames: ['鸡胸肉', '西兰花'],
    dislikeNames: [],
    nlText: '减脂午餐，能量约 480 kcal、蛋白质 32 g、脂肪 15 g、低钠 450 mg，喜欢鸡胸肉和西兰花',
  },
  {
    id: 'low_sodium_fiber',
    label: '控钠高纤护心',
    desc: '460 kcal · 膳食纤维 ≥ 8 g · 钠 ≤ 250 mg',
    tag: 'hit',
    targets: { energy_kcal: 460, fiber_g: 8, sodium_mg: 250 },
    likeNames: ['藜麦', '菠菜'],
    dislikeNames: [],
    nlText: '控钠高纤餐，能量约 460 kcal、膳食纤维 8 g、钠低于 250 mg，喜欢藜麦和菠菜',
  },
  {
    id: 'strict_custom',
    label: '超严约束（触发定制导流）',
    desc: '420 kcal · 蛋白 50 g · 脂肪 8 g · 含黑松露',
    tag: 'miss',
    targets: { energy_kcal: 420, protein_g: 50, fat_g: 8, sodium_mg: 200 },
    likeNames: ['鸡胸肉'],
    dislikeNames: [],
    nlText: '我想要能量 420 kcal、蛋白质 50 g、脂肪 8 g、低钠 200 mg、搭配黑松露和鸡胸肉的减脂增肌餐',
  },
]

const activePresetId = ref<string>('balanced_tail')
const targets = reactive<Partial<Record<NutrientKey, number | undefined>>>({
  energy_kcal: 550, protein_g: 35, fat_g: undefined, carbs_g: undefined, fiber_g: undefined, sodium_mg: 500,
})
const likes = ref<string[]>([])
const dislikes = ref<string[]>([])
const quickText = ref('')

const loading = ref(false)
const error = ref('')
const result = ref<RecipeQaPredictResult | null>(null)
const selectedCandidateIndex = ref(0)
const selectedGraphNode = ref<SubgraphNode | null>(null)

const fmt = (value?: number | null) => value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: 2 })

function idsFromNames(names: string[]): string[] {
  const found: string[] = []
  for (const name of names) {
    const hit = props.ingredients.find(i => i.name === name || i.name.includes(name) || name.includes(i.name))
    if (hit && !found.includes(hit.id)) found.push(hit.id)
  }
  return found
}

function composeQuerySummary(): string {
  const parts: string[] = []
  if (targets.energy_kcal) parts.push(`能量 ${targets.energy_kcal} kcal`)
  if (targets.protein_g) parts.push(`蛋白质 ${targets.protein_g} g`)
  if (targets.fat_g) parts.push(`脂肪 ${targets.fat_g} g`)
  if (targets.carbs_g) parts.push(`碳水 ${targets.carbs_g} g`)
  if (targets.fiber_g) parts.push(`膳食纤维 ${targets.fiber_g} g`)
  if (targets.sodium_mg) parts.push(`钠低于 ${targets.sodium_mg} mg`)
  const byId = new Map(props.ingredients.map(i => [i.id, i.name]))
  const likeNames = likes.value.map(id => byId.get(id)).filter((x): x is string => Boolean(x))
  const dislikeNames = dislikes.value.map(id => byId.get(id)).filter((x): x is string => Boolean(x))
  if (likeNames.length) parts.push(`喜欢${likeNames.join('和')}`)
  if (dislikeNames.length) parts.push(`不吃${dislikeNames.join('和')}`)
  return parts.length ? `个性化推荐：${parts.join('、')}` : '推荐营养均衡的个性化食谱'
}

function applyPreset(preset: ProfilePreset, runNow = true): void {
  activePresetId.value = preset.id
  for (const k of keys) targets[k] = preset.targets[k]
  likes.value = idsFromNames(preset.likeNames)
  dislikes.value = idsFromNames(preset.dislikeNames)
  quickText.value = preset.tag === 'miss' ? preset.nlText : ''
  if (runNow) {
    void runRecommend(preset.tag === 'miss' ? preset.nlText : undefined, preset.tag !== 'miss')
  }
}

async function runRecommend(explicitText?: string, useStructured = true): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const queryStr = (explicitText ?? quickText.value.trim()) || composeQuerySummary()
    const overrides = useStructured ? {
      targets: Object.fromEntries(
        Object.entries(targets).filter(([, v]) => typeof v === 'number' && Number.isFinite(v) && v > 0),
      ) as Partial<Record<NutrientKey, number>>,
      likes: likes.value,
      dislikes: dislikes.value,
    } : undefined
    const res = await api.recipeQaPredict(queryStr, props.nutritionDataset, overrides)
    result.value = res
    selectedCandidateIndex.value = 0
    selectedGraphNode.value = res.subgraph.nodes[0] ?? null

    if (!useStructured) {
      // Sync NLP-parsed constraints back into the structured form
      for (const k of keys) targets[k] = res.parsed.targets[k]
      likes.value = [...res.parsed.likes]
      dislikes.value = [...res.parsed.dislikes]
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '个性化食谱推荐计算失败'
  } finally {
    loading.value = false
  }
}

async function parseQuickSentence(): Promise<void> {
  if (!quickText.value.trim()) return
  activePresetId.value = ''
  await runRecommend(quickText.value.trim(), false)
}

function relaxAndRetry(): void {
  activePresetId.value = ''
  quickText.value = ''
  if (targets.energy_kcal) targets.energy_kcal = Math.round(Math.max(450, Math.min(600, targets.energy_kcal)))
  if (targets.protein_g && targets.protein_g > 42) targets.protein_g = 35
  if (targets.fat_g && targets.fat_g < 14) targets.fat_g = 18
  if (targets.sodium_mg && targets.sodium_mg < 350) targets.sodium_mg = 450
  void runRecommend(undefined, true)
}

const activeRecipe = computed<Recommendation | null>(() => {
  if (!result.value) return null
  if (result.value.kg_hit) {
    return result.value.matched_recipes[selectedCandidateIndex.value] ?? result.value.matched_recipes[0] ?? null
  }
  return result.value.closest_recipe
})

const activeSubgraph = computed(() => {
  if (!result.value) return null
  const recipe = activeRecipe.value
  if (recipe && result.value.subgraphs?.[recipe.id]) {
    return result.value.subgraphs[recipe.id]!
  }
  return result.value.subgraph
})

function selectCandidate(idx: number): void {
  selectedCandidateIndex.value = idx
  const recipe = result.value?.matched_recipes[idx]
  const sg = (recipe && result.value?.subgraphs?.[recipe.id]) ?? result.value?.subgraph
  selectedGraphNode.value = sg?.nodes[0] ?? null
}

// Anti-overlap radial layout: place all outer nodes evenly around full 360° with dual-ring stagger
const graphLayout = computed(() => {
  const sg = activeSubgraph.value
  if (!sg || !sg.nodes.length) {
    return {
      nodes: [] as (SubgraphNode & { x: number; y: number; w: number })[],
      edges: [] as { id: string; x1: number; y1: number; x2: number; y2: number; mx: number; my: number; relation: string; kind: string }[],
    }
  }
  const cx = 320, cy = 230
  const center = sg.nodes.find(n => n.id === sg.focus) ?? sg.nodes[0]!
  const others = sg.nodes.filter(n => n.id !== center.id)
  const ingNodes = others.filter(n => n.type === '食材' || n.type === '长尾食材')
  const extraNodes = others.filter(n => n.type !== '食材' && n.type !== '长尾食材' && n.type !== '营养属性')
  const nutNodes = others.filter(n => n.type === '营养属性')
  const ordered = [...ingNodes, ...extraNodes, ...nutNodes]

  const pos = new Map<string, { x: number; y: number }>()
  pos.set(center.id, { x: cx, y: cy })

  const total = ordered.length
  const startAngle = -Math.PI * 0.78
  ordered.forEach((n, idx) => {
    const angle = startAngle + (2 * Math.PI * idx) / Math.max(1, total)
    const rx = total > 10 ? (idx % 2 === 0 ? 225 : 178) : 205
    const ry = total > 10 ? (idx % 2 === 0 ? 182 : 144) : 168
    pos.set(n.id, {
      x: Math.round(cx + rx * Math.cos(angle)),
      y: Math.round(cy + ry * Math.sin(angle)),
    })
  })

  const laidNodes = sg.nodes.map(n => {
    const p = pos.get(n.id) ?? { x: cx, y: cy }
    const labelLen = Math.min(n.label.length, 9)
    const w = n.type === '食谱' ? Math.max(96, labelLen * 13 + 22) : Math.max(66, labelLen * 11 + 18)
    return { ...n, x: p.x, y: p.y, w }
  })
  const map = new Map(laidNodes.map(n => [n.id, n]))
  const laidEdges = sg.edges.map(e => {
    const a = map.get(e.source)
    const b = map.get(e.target)
    if (!a || !b) return null
    return {
      id: e.id, x1: a.x, y1: a.y, x2: b.x, y2: b.y,
      mx: Math.round(a.x * 0.42 + b.x * 0.58),
      my: Math.round(a.y * 0.42 + b.y * 0.58) - 4,
      relation: e.relation, kind: e.kind,
    }
  }).filter((e): e is NonNullable<typeof e> => e !== null)

  return { nodes: laidNodes, edges: laidEdges }
})

function nodeFill(type: string): string {
  if (type === '食谱') return '#116e9e'
  if (type === '长尾食材') return '#d97324'
  if (type === '食材') return '#1688c0'
  if (type === '营养属性') return '#5c6bc0'
  return '#3b8d99'
}

function goAiCustomize(autoRun = true): void {
  const recipe = activeRecipe.value
  const fallbackId = recipe?.id || result.value?.closest_recipe?.id || ''
  const cleanTargets = Object.fromEntries(
    Object.entries(targets).filter(([, v]) => typeof v === 'number' && v > 0),
  ) as Partial<Record<NutrientKey, number>>
  emit('open-ai-customize', {
    question: result.value?.question || composeQuerySummary(),
    recipeId: fallbackId,
    targets: cleanTargets,
    likes: [...likes.value],
    dislikes: [...dislikes.value],
    autoRun,
  })
}

function goDiyCustomize(): void {
  const recipe = activeRecipe.value
  if (!recipe) return
  const byName = new Map(props.ingredients.map(i => [i.name, i.id]))
  const mappedParts = recipe.ingredients
    .map(i => ({ id: byName.get(i.name) ?? '', grams: i.grams }))
    .filter(p => Boolean(p.id))
  if (!mappedParts.length) return
  const cleanTargets = Object.fromEntries(
    Object.entries(targets).filter(([, v]) => typeof v === 'number' && v > 0),
  ) as Partial<Record<NutrientKey, number>>
  emit('open-diy-customize', {
    name: recipe.name,
    servings: recipe.servings || 1,
    parts: mappedParts,
    targets: cleanTargets,
  })
}

function applySeedPair(): void {
  if (!props.seedPair) return
  activePresetId.value = ''
  quickText.value = ''
  const pairIds = idsFromNames([props.seedPair.first, props.seedPair.second])
  likes.value = pairIds
  dislikes.value = []
  targets.energy_kcal = 550
  targets.protein_g = 35
  targets.sodium_mg = 500
  targets.fat_g = undefined
  targets.carbs_g = undefined
  targets.fiber_g = undefined
  void runRecommend(
    `推荐结合${props.seedPair.first}和${props.seedPair.second}的个性化营养食谱（约 550 kcal、蛋白质 35 g、低钠 500 mg）`,
    pairIds.length > 0,
  )
}

onMounted(() => {
  if (props.seedPair) {
    applySeedPair()
  } else {
    applyPreset(presets[0]!, true)
  }
})

watch(() => props.seedPair?.nonce, () => {
  if (props.seedPair) applySeedPair()
})
</script>

<template>
  <div class="rp-page">
    <header class="rp-header">
      <div>
        <p class="rp-eyebrow">PERSONALIZED RECIPE RECOMMENDATION</p>
        <h2>个性化营养食谱推荐</h2>
        <p>设定个人饮食画像、营养目标与食材偏好/忌口，系统结合营养知识图谱的长尾搭配推理生成可解释的 Top-K 食谱推荐；超约束未命中时自动流转至「个性化营养食谱定制」。</p>
      </div>
    </header>

    <p v-if="error" class="rp-error" role="alert">{{ error }}</p>

    <!-- 区块 1：结构化用户画像与营养约束面板 -->
    <section class="rp-profile-card">
      <div class="rp-preset-bar">
        <span class="rp-bar-label">典型画像模板</span>
        <div class="rp-preset-list">
          <button
            v-for="p in presets"
            :key="p.id"
            type="button"
            class="rp-preset-btn"
            :class="{ active: activePresetId === p.id }"
            @click="applyPreset(p, true)"
          >
            <strong>{{ p.label }}</strong>
            <small>{{ p.desc }}</small>
          </button>
        </div>
      </div>

      <div class="rp-constraints">
        <div class="rp-targets-row">
          <label v-for="k in keys" :key="k">
            <span>{{ summary.nutrients[k] }}</span>
            <input v-model.number="targets[k]" type="number" min="1" step="any" placeholder="不限" @input="activePresetId = ''">
          </label>
        </div>

        <div class="rp-pickers-row">
          <div class="rp-picker-box">
            <div class="rp-picker-head">
              <label for="rp-likes">偏好食材（含长尾食材自动触发图谱补全）</label>
              <span>已选 {{ likes.length }} 项</span>
            </div>
            <v-autocomplete
              id="rp-likes"
              v-model="likes"
              multiple chips closable-chips clearable
              density="compact" variant="outlined" hide-details
              label="搜索并选择偏好食材"
              :items="ingredients.map(i => ({ title: i.name + (i.tail ? ' · 长尾' : ''), value: i.id, props: { disabled: dislikes.includes(i.id) } }))"
              item-title="title" item-value="value"
              @update:model-value="activePresetId = ''"
            />
          </div>
          <div class="rp-picker-box">
            <div class="rp-picker-head">
              <label for="rp-dislikes">忌口 / 过敏排除（严格过滤）</label>
              <span>已选 {{ dislikes.length }} 项</span>
            </div>
            <v-autocomplete
              id="rp-dislikes"
              v-model="dislikes"
              multiple chips closable-chips clearable
              density="compact" variant="outlined" hide-details
              label="搜索并选择需排除的食材"
              :items="ingredients.map(i => ({ title: i.name, value: i.id, props: { disabled: likes.includes(i.id) } }))"
              item-title="title" item-value="value"
              @update:model-value="activePresetId = ''"
            />
          </div>
        </div>

        <div class="rp-action-bar">
          <form class="rp-quick-nl" @submit.prevent="parseQuickSentence">
            <input v-model="quickText" placeholder="也可用一句话快速填充条件（例如：420 kcal、蛋白 50g、不吃三文鱼）…">
            <button type="submit" class="rp-btn-ghost sm" :disabled="loading || !quickText.trim()">解析并推荐</button>
          </form>
          <button type="button" class="rp-btn-primary" :disabled="loading" @click="runRecommend(undefined, true)">
            {{ loading ? '正在推理匹配…' : '开始个性化食谱推荐 →' }}
          </button>
        </div>
      </div>
    </section>

    <!-- 区块 2：知识图谱长尾搭配推理条（内嵌推理层，打通预测与推荐） -->
    <section v-if="result && (activeRecipe?.inferred_links.length || result.kg_evidence.length)" class="rp-kg-strip">
      <div class="rp-kg-strip-head">
        <span class="rp-strip-badge">KG 推理补全</span>
        <strong>营养知识图谱搭配推理已参与本次排序</strong>
        <small>基于共享食材特征与图谱置信度，自动补全长尾食材关联路径</small>
      </div>
      <div class="rp-kg-chips">
        <span v-for="(link, idx) in (activeRecipe?.inferred_links ?? [])" :key="'inf-'+idx" class="rp-chip inferred">
          长尾补全：{{ link.requested }} ⟶ {{ link.matched }}（关联分 {{ link.score.toFixed(2) }}）
        </span>
        <span v-for="t in result.kg_evidence.slice(0, 4)" :key="'kg-'+t.id" class="rp-chip observed">
          {{ t.head }} —[{{ t.relation }}]→ {{ t.tail }}（{{ Math.round((t.confidence ?? 0) * 100) }}%）
        </span>
      </div>
    </section>

    <!-- 区块 3A：命中现成食谱 — Top-K 推荐列表 + 防重叠食谱营养关系图 -->
    <section v-if="result && result.kg_hit && activeRecipe" class="rp-dual">
      <div class="rp-answer-pane">
        <div class="rp-pane-head">
          <div>
            <span class="rp-hit-badge">✓ 推荐完成 · Top-{{ result.matched_recipes.length }} 排序</span>
            <h3>个性化推荐食谱与营养核验</h3>
          </div>
          <div class="rp-head-btns">
            <button class="rp-btn-ghost sm" type="button" @click="goDiyCustomize">自拟配方评分 →</button>
            <button class="rp-btn-primary sm" type="button" @click="goAiCustomize(true)">克重精调与AI定制 →</button>
          </div>
        </div>

        <p class="rp-answer-summary">{{ result.answer_summary }}</p>

        <div v-if="result.matched_recipes.length > 1" class="rp-cand-tabs">
          <button
            v-for="(cand, idx) in result.matched_recipes.slice(0, 5)"
            :key="cand.id"
            type="button"
            :class="{ active: selectedCandidateIndex === idx }"
            @click="selectCandidate(idx)"
          >
            TOP {{ idx + 1 }} · {{ cand.name }}（{{ cand.score.toFixed(2) }}）{{ cand.inferred_links.length ? ' · 图谱补全' : '' }}
          </button>
        </div>

        <table class="rp-kv-table">
          <tbody>
            <tr><th>推荐食谱</th><td><strong>{{ activeRecipe.name }}</strong>（{{ activeRecipe.servings }} 份）</td></tr>
            <tr><th>食材配比</th><td>{{ activeRecipe.ingredients.map(i => `${i.name} ${fmt(i.grams)}g`).join(' · ') }}</td></tr>
            <tr>
              <th>综合得分拆解</th>
              <td>
                <strong>{{ fmt(activeRecipe.score) }}</strong>
                <small>　（营养适配 {{ fmt(activeRecipe.nutrition_score) }} · 口味偏好 {{ fmt(activeRecipe.preference_score) }}）</small>
              </td>
            </tr>
            <tr v-for="k in keys" :key="k">
              <th>{{ summary.nutrients[k] }}</th>
              <td>
                <strong>{{ fmt(activeRecipe.nutrition[k]) }}</strong>
                <small v-if="result.parsed.targets[k]">　（目标：{{ fmt(result.parsed.targets[k]) }}）</small>
              </td>
            </tr>
            <tr v-if="activeRecipe.tail_ingredients.length"><th>包含长尾食材</th><td>{{ activeRecipe.tail_ingredients.join('、') }}</td></tr>
          </tbody>
        </table>
      </div>

      <div class="rp-graph-pane">
        <div class="rp-pane-head">
          <div>
            <span class="rp-sub-eyebrow">RECIPE NUTRITION GRAPH</span>
            <h3>食谱—食材—营养关系图</h3>
          </div>
          <small>点击节点查看属性详情</small>
        </div>

        <svg class="rp-svg" viewBox="0 0 640 460" role="img" aria-label="食谱营养关系图">
          <g v-for="edge in graphLayout.edges" :key="edge.id">
            <line
              :x1="edge.x1" :y1="edge.y1" :x2="edge.x2" :y2="edge.y2"
              :stroke="edge.kind === 'inferred' ? '#d97324' : (edge.kind === 'target' ? '#5c6bc0' : '#9cc2d6')"
              :stroke-dasharray="edge.kind === 'inferred' ? '5 4' : undefined"
              stroke-width="1.6"
            />
            <text :x="edge.mx" :y="edge.my" text-anchor="middle" font-size="9.5" fill="#526f82">{{ edge.relation }}</text>
          </g>
          <g v-for="node in graphLayout.nodes" :key="node.id" class="rp-svg-node" @click="selectedGraphNode = node">
            <rect
              :x="node.x - node.w / 2"
              :y="node.y - (node.type === '食谱' ? 18 : 14)"
              :width="node.w"
              :height="node.type === '食谱' ? 36 : 28"
              :rx="node.type === '食谱' ? 18 : 14"
              :fill="nodeFill(node.type)"
              :stroke="selectedGraphNode?.id === node.id ? '#0b344d' : '#fff'"
              :stroke-width="selectedGraphNode?.id === node.id ? 3 : 2"
            />
            <text
              :x="node.x"
              :y="node.y + 4"
              text-anchor="middle"
              fill="#fff"
              :font-size="node.type === '食谱' ? 11.5 : 10"
              font-weight="700"
            >
              {{ node.label.length > 9 ? node.label.slice(0, 8) + '…' : node.label }}
            </text>
          </g>
        </svg>

        <div class="rp-legend">
          <span><i style="background:#116e9e"></i>推荐食谱</span>
          <span><i style="background:#1688c0"></i>常规食材</span>
          <span><i style="background:#d97324"></i>长尾食材 / 补全</span>
          <span><i style="background:#5c6bc0"></i>六项营养指标</span>
          <span><i style="background:#3b8d99"></i>知识图谱实体</span>
        </div>

        <div v-if="selectedGraphNode" class="rp-node-inspector">
          <strong>{{ selectedGraphNode.label }}</strong> <em>{{ selectedGraphNode.type }}</em>
          <div class="rp-node-attrs">
            <span v-for="(val, key) in selectedGraphNode.attrs" :key="key">{{ key }}：<b>{{ val }}</b></span>
          </div>
        </div>
      </div>
    </section>

    <!-- 区块 3B：约束过严未命中现成食谱 — 差距诊断 + 导流至第 4 模块定制 -->
    <section v-else-if="result && !result.kg_hit" class="rp-miss-screen">
      <div class="rp-miss-banner">
        <span class="rp-miss-icon">!</span>
        <div>
          <p class="rp-miss-kicker">STRICT CONSTRAINTS · CUSTOMIZATION RECOMMENDED</p>
          <h3>现有食谱库中没有完全满足全部条件的现成食谱</h3>
          <p>系统已完成营养目标与食材偏好核查，当前约束较严格或包含未收录食材。建议放宽条件重推，或一键转入「个性化营养食谱定制」精调克重并调用大模型生成专属方案。</p>
        </div>
      </div>

      <div class="rp-miss-grid">
        <article class="rp-miss-box">
          <h4>差距诊断</h4>
          <ul>
            <li v-for="(reason, idx) in result.miss_reasons" :key="idx">{{ reason }}</li>
          </ul>
          <div class="rp-miss-parsed">
            <strong>当前条件：</strong>
            <span>{{ result.parsed.semantic_elements.how }}</span>
            <span v-if="result.parsed.likes_names.length"> · 偏好：{{ result.parsed.likes_names.join('、') }}</span>
            <span v-if="result.parsed.dislikes_names.length"> · 排除：{{ result.parsed.dislikes_names.join('、') }}</span>
          </div>
        </article>

        <article class="rp-miss-box">
          <h4>最接近的候选基础食谱（可直接带入定制调量）</h4>
          <template v-if="result.closest_recipe">
            <p class="rp-closest-title">
              <strong>{{ result.closest_recipe.name }}</strong>
              <span>营养适配分 {{ fmt(result.closest_recipe.nutrition_score) }}</span>
            </p>
            <p class="rp-closest-parts">{{ result.closest_recipe.ingredients.map(i => `${i.name} ${fmt(i.grams)}g`).join(' · ') }}</p>
            <div class="rp-closest-pills">
              <span v-for="k in keys" :key="k">{{ summary.nutrients[k] }}：{{ fmt(result.closest_recipe.nutrition[k]) }}</span>
            </div>
          </template>
          <p v-else class="muted">当前排除条件较广，进入定制模块后可自由选择基础食谱重新搭配。</p>
        </article>
      </div>

      <div class="rp-miss-actions">
        <button class="rp-btn-ghost" type="button" @click="relaxAndRetry">适当放宽约束重新推荐</button>
        <button class="rp-btn-primary lg" type="button" @click="goAiCustomize(true)">
          转入「个性化营养食谱定制」精调克重并生成 →
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.rp-page{display:grid;gap:16px}
.rp-eyebrow{margin:0;font-size:11px;font-weight:800;letter-spacing:.15em;color:#1688c0}
.rp-header h2{margin:6px 0;font-size:25px;color:#163b53}
.rp-header p{margin:0;color:#688091;font-size:13.5px;line-height:1.6}
.rp-error{margin:0;padding:11px 14px;border-radius:10px;background:#fdeeee;color:#a53030;border:1px solid #f4c7c7;font-size:13px}
.rp-profile-card{background:#fff;border:1px solid #dde9f1;border-radius:16px;padding:18px;display:grid;gap:14px;box-shadow:0 8px 24px #1844610a}
.rp-preset-bar{display:grid;gap:8px}
.rp-bar-label{font-size:11.5px;font-weight:800;color:#527185;letter-spacing:.06em}
.rp-preset-list{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.rp-preset-btn{text-align:left;padding:10px 12px;border:1px solid #d7e7f1;border-radius:12px;background:#f7fbfe;cursor:pointer;transition:all .15s;display:grid;gap:3px}
.rp-preset-btn strong{font-size:13px;color:#163b53}
.rp-preset-btn small{font-size:11px;color:#688091;line-height:1.4}
.rp-preset-btn:hover{border-color:#8ec8e3;background:#eef7fc}
.rp-preset-btn.active{border-color:#1688c0;background:#e6f4fb;box-shadow:0 4px 12px #1688c018}
.rp-preset-btn.active strong{color:#0f6d9c}
.rp-constraints{display:grid;gap:12px;padding-top:12px;border-top:1px dashed #dceaf3}
.rp-targets-row{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}
.rp-targets-row label{display:grid;gap:4px;font-size:11.5px;font-weight:700;color:#385d73}
.rp-targets-row input{padding:7px 9px;border:1px solid #cde0ec;border-radius:8px;background:#fff;font-size:12.5px;color:#173b52;outline:none}
.rp-targets-row input:focus{border-color:#1688c0}
.rp-pickers-row{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.rp-picker-box{display:grid;gap:6px;background:#f7fbfe;padding:10px 12px;border-radius:10px;border:1px solid #e1edf5}
.rp-picker-head{display:flex;justify-content:space-between;align-items:center;font-size:12px;font-weight:700;color:#254e66}
.rp-picker-head span{font-size:11px;color:#1688c0}
.rp-action-bar{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.rp-quick-nl{display:flex;gap:8px;flex:1;min-width:260px}
.rp-quick-nl input{flex:1;padding:9px 12px;border:1px solid #d0e2ee;border-radius:9px;font-size:12.5px;color:#173b52;background:#fbfdff;outline:none}
.rp-quick-nl input:focus{border-color:#1688c0}
.rp-btn-primary{border:0;border-radius:10px;background:#1688c0;color:#fff;padding:10px 18px;font-weight:700;font-size:13px;cursor:pointer}
.rp-btn-primary:hover{background:#0d75a8}
.rp-btn-primary:disabled{opacity:.55;cursor:not-allowed}
.rp-btn-primary.sm{padding:6px 12px;font-size:12px}
.rp-btn-primary.lg{padding:11px 20px;font-size:13.5px}
.rp-btn-ghost{border:1px solid #c9dfed;border-radius:10px;background:#fff;color:#166c99;padding:9px 14px;font-weight:700;font-size:13px;cursor:pointer}
.rp-btn-ghost.sm{padding:6px 11px;font-size:12px}
.rp-btn-ghost:hover{background:#eef7fc}
.rp-kg-strip{background:linear-gradient(135deg,#f1f9fe,#f8fcff);border:1px solid #cde4f2;border-radius:14px;padding:12px 16px;display:grid;gap:8px}
.rp-kg-strip-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.rp-strip-badge{padding:2px 9px;border-radius:999px;background:#1688c0;color:#fff;font-size:11px;font-weight:800}
.rp-kg-strip-head strong{font-size:13px;color:#163b53}
.rp-kg-strip-head small{font-size:11.5px;color:#627e91}
.rp-kg-chips{display:flex;gap:8px;flex-wrap:wrap}
.rp-chip{font-size:12px;padding:4px 10px;border-radius:999px;font-weight:600}
.rp-chip.inferred{background:#fff2e4;color:#b85811;border:1px solid #f4cfb0}
.rp-chip.observed{background:#fff;color:#165f87;border:1px solid #cfe3f0}
.rp-dual{display:grid;grid-template-columns:1fr 1.08fr;gap:16px;align-items:start}
.rp-answer-pane,.rp-graph-pane{background:#fff;border:1px solid #dde9f1;border-radius:16px;padding:18px;display:grid;gap:12px;box-shadow:0 8px 24px #1844610a}
.rp-pane-head{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;border-bottom:1px solid #e5eff5;padding-bottom:10px}
.rp-pane-head h3{margin:4px 0 0;font-size:17px;color:#163b53}
.rp-head-btns{display:flex;gap:8px;flex-wrap:wrap}
.rp-hit-badge{display:inline-block;padding:2px 9px;border-radius:999px;background:#dff2fb;color:#1273a3;font-size:11px;font-weight:800}
.rp-sub-eyebrow{font-size:10px;font-weight:800;letter-spacing:.14em;color:#1688c0}
.rp-answer-summary{margin:0;font-size:13px;line-height:1.65;color:#244b61;background:#f2f9fd;padding:11px 13px;border-radius:10px;border-left:3px solid #1688c0}
.rp-cand-tabs{display:flex;gap:6px;flex-wrap:wrap}
.rp-cand-tabs button{border:1px solid #d3e5f0;background:#fff;color:#2b556e;border-radius:8px;padding:5px 10px;font-size:12px;cursor:pointer}
.rp-cand-tabs button.active{background:#1688c0;color:#fff;border-color:#1688c0;font-weight:700}
.rp-kv-table{width:100%;border-collapse:collapse;font-size:12.5px}
.rp-kv-table th,.rp-kv-table td{padding:8px 10px;border-bottom:1px solid #e7f0f5;text-align:left}
.rp-kv-table th{width:128px;color:#4f6f82;background:#f5fafd;font-weight:700}
.rp-kv-table td strong{color:#163b53}
.rp-kv-table td small{color:#758c9b}
.rp-svg{width:100%;height:420px;background:#f7fbfe;border:1px solid #e1edf5;border-radius:12px}
.rp-svg-node{cursor:pointer}
.rp-legend{display:flex;gap:14px;flex-wrap:wrap;font-size:11.5px;color:#5a7585}
.rp-legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:middle}
.rp-node-inspector{padding:11px 13px;border-radius:10px;background:#f2f9fd;border:1px solid #d9eaf4;font-size:12px}
.rp-node-inspector strong{color:#163b53;font-size:13.5px}
.rp-node-inspector em{font-style:normal;margin-left:8px;padding:2px 8px;border-radius:999px;background:#dff1fa;color:#1376a8;font-size:11px;font-weight:700}
.rp-node-attrs{display:flex;flex-wrap:wrap;gap:10px;margin-top:6px;color:#547080}
.rp-node-attrs b{color:#163b53}
.rp-miss-screen{background:#fff;border:1px solid #f0d7be;border-radius:18px;padding:22px;display:grid;gap:16px;box-shadow:0 10px 26px #a35a180d}
.rp-miss-banner{display:flex;gap:16px;align-items:flex-start;padding:16px;border-radius:14px;background:linear-gradient(135deg,#fff8f1,#fef3e7);border:1px solid #f5d8b8}
.rp-miss-icon{width:42px;height:42px;border-radius:12px;display:grid;place-items:center;background:#e37a24;color:#fff;font-size:22px;font-weight:900;flex:none}
.rp-miss-kicker{margin:0;font-size:11px;font-weight:800;letter-spacing:.14em;color:#c76314}
.rp-miss-banner h3{margin:4px 0 6px;font-size:19px;color:#6e3207}
.rp-miss-banner p{margin:0;color:#82532c;font-size:13px;line-height:1.6}
.rp-miss-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.rp-miss-box{border:1px solid #e1ecf3;border-radius:14px;padding:15px;background:#fafdff}
.rp-miss-box h4{margin:0 0 10px;font-size:14px;color:#163b53}
.rp-miss-box ul{margin:0;padding-left:18px;display:grid;gap:6px;color:#7a4119;font-size:13px;line-height:1.6}
.rp-miss-parsed{margin-top:12px;padding-top:10px;border-top:1px dashed #d8e7f0;font-size:12px;color:#506c7c}
.rp-closest-title{display:flex;justify-content:space-between;align-items:center;margin:0 0 6px;font-size:14px}
.rp-closest-title span{font-size:12px;color:#1688c0;font-weight:700}
.rp-closest-parts{margin:0 0 10px;font-size:12.5px;color:#617887}
.rp-closest-pills{display:flex;flex-wrap:wrap;gap:6px}
.rp-closest-pills span{font-size:11.5px;padding:3px 9px;border-radius:999px;background:#eaf5fb;color:#1b5c7a}
.rp-miss-actions{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding-top:4px}
@media(max-width:1050px){.rp-preset-list{grid-template-columns:repeat(2,minmax(0,1fr))}.rp-dual,.rp-miss-grid,.rp-pickers-row{grid-template-columns:1fr}.rp-targets-row{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:640px){.rp-preset-list,.rp-targets-row{grid-template-columns:1fr}}
</style>

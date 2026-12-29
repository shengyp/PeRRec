<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api'
import type { IngredientRow, ModelOption, NutrientKey, RecipeRagGenerateResult, RecipeSummary, Summary } from '../types'

export interface AiCustomizeSeed {
  question?: string
  recipeId: string
  ingredientIds?: string[]
  targets: Partial<Record<NutrientKey, number>>
  constraints?: Record<string, unknown>
  likes: string[]
  dislikes: string[]
  autoRun?: boolean
  nonce: number
}

const props = defineProps<{
  summary: Summary
  ingredients: IngredientRow[]
  nutritionDataset: 'current' | 'demo'
  seed?: AiCustomizeSeed | null
}>()

const keys: NutrientKey[] = ['energy_kcal', 'protein_g', 'fat_g', 'carbs_g', 'fiber_g', 'sodium_mg']
const recipes = ref<RecipeSummary[]>([])
const models = ref<ModelOption[]>([])
const recipeId = ref('')
const ingredientIds = ref<string[]>([])
const activeConstraints = ref<Record<string, unknown> | undefined>(undefined)
const modelId = ref('')
const customQuestion = ref('按我的六项营养目标自动精调食材克重，并生成一份清晰可执行的定制食谱方案')
const likes = ref<string[]>([])
const dislikes = ref<string[]>([])
const targets = reactive<Record<NutrientKey, number>>({
  energy_kcal: 550, protein_g: 35, fat_g: 20, carbs_g: 60, fiber_g: 8, sodium_mg: 500,
})
const manualGrams = reactive<Record<string, number>>({})
const ragResult = ref<RecipeRagGenerateResult | null>(null)
const generating = ref(false)
const error = ref('')

const fmt = (value?: number | null) => value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: 2 })

function formatMarkdown(text: string): string {
  const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  const inline = (s: string) => esc(s).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  const lines = text.replace(/\r\n/g, '\n').split('\n')
  const out: string[] = []
  let inList = false
  const closeList = () => { if (inList) { out.push('</ul>'); inList = false } }
  for (const raw of lines) {
    const line = raw.trim()
    if (!line) { closeList(); continue }
    const h = line.match(/^#{1,4}\s+(.+)$/)
    if (h) { closeList(); out.push(`<h5>${inline(h[1]!)}</h5>`); continue }
    const li = line.match(/^[-*•]\s+(.+)$/)
    if (li) { if (!inList) { out.push('<ul>'); inList = true } out.push(`<li>${inline(li[1]!)}</li>`); continue }
    closeList()
    out.push(`<p>${inline(line)}</p>`)
  }
  closeList()
  return out.join('')
}

function applySeed(s: AiCustomizeSeed | null | undefined): void {
  if (!s) return
  if (s.recipeId && recipes.value.some(r => r.id === s.recipeId)) {
    recipeId.value = s.recipeId
  }
  ingredientIds.value = s.ingredientIds ? [...s.ingredientIds] : []
  activeConstraints.value = s.constraints ? { ...s.constraints } : undefined
  if (s.question) customQuestion.value = s.question
  for (const k of keys) {
    const val = s.targets[k]
    if (typeof val === 'number' && val > 0) targets[k] = val
  }
  likes.value = [...s.likes]
  dislikes.value = [...s.dislikes]
  if (s.autoRun) void runGenerate(false)
}

onMounted(async () => {
  try {
    const recipeList = await api.recipes(props.nutritionDataset)
    recipes.value = recipeList
    recipeId.value = recipeList[0]?.id ?? ''
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '加载基础食谱失败'
  }
  api.models().then(catalog => {
    models.value = catalog.models
    modelId.value = catalog.default || catalog.models[0]?.id || ''
    if (props.seed) applySeed(props.seed)
  }).catch(() => {
    if (!models.value.length) {
      models.value = [{ id: 'deepseek-v3.2', label: 'deepseek-v3.2', provider: 'deepseek', model_type: 'api', available: true, configured: true, message: '默认 DeepSeek 模型' }]
      modelId.value = 'deepseek-v3.2'
    }
    if (props.seed) applySeed(props.seed)
  })
})

watch(() => props.seed?.nonce, () => {
  if (props.seed) applySeed(props.seed)
})

async function runGenerate(useManual = false): Promise<void> {
  if (!recipeId.value && !ingredientIds.value.length) { error.value = '请先选择一个基础食谱'; return }
  generating.value = true
  error.value = ''
  try {
    const custom = useManual && Object.keys(manualGrams).length ? { ...manualGrams } : undefined
    const res = await api.recipeQaRagGenerate({
      question: customQuestion.value.trim() || '按目标生成定制营养食谱',
      nutrition_dataset: props.nutritionDataset,
      recipe_id: ingredientIds.value.length ? '' : recipeId.value,
      ingredient_ids: ingredientIds.value.length ? ingredientIds.value : undefined,
      targets: { ...targets },
      constraints: activeConstraints.value,
      likes: likes.value,
      dislikes: dislikes.value,
      model_id: modelId.value,
      custom_grams: custom,
    })
    ragResult.value = res
    for (const k of Object.keys(manualGrams)) delete manualGrams[k]
    for (const part of res.refined.ingredients) {
      manualGrams[part.id] = part.grams
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '克重调整与定制食谱生成失败'
  } finally {
    generating.value = false
  }
}
</script>

<template>
  <div class="rc-page">
    <header class="rc-header">
      <div>
        <p class="rc-eyebrow">PORTION REFINING &amp; LLM CUSTOMIZATION</p>
        <h2>智能克重与大模型食谱定制</h2>
        <p>承接推荐阶段未完全满足或需微调的食谱：先按六项营养目标自动精调食材克重并逐项验算，再结合营养知识图谱调用营养大模型中心模型生成可执行的定制方案。</p>
      </div>
    </header>

    <p v-if="error" class="rc-error" role="alert">{{ error }}</p>

    <section class="rc-grid">
      <div class="rc-left">
        <div class="rc-controls">
          <label>基础食谱
            <select v-model="recipeId">
              <option v-for="r in recipes" :key="r.id" :value="r.id">{{ r.name }}</option>
            </select>
          </label>
          <label>生成模型（同步自营养大模型中心）
            <select v-model="modelId">
              <option v-for="m in models" :key="m.id" :value="m.id" :disabled="!m.available">
                {{ m.label }} · {{ m.provider }}
              </option>
            </select>
          </label>
        </div>

        <label class="rc-note-input">定制需求说明
          <input v-model="customQuestion" maxlength="200" placeholder="例如：高蛋白低钠晚餐，适合减脂增肌">
        </label>

        <div class="rc-target-inputs">
          <label v-for="k in keys" :key="k">{{ summary.nutrients[k] }}<input v-model.number="targets[k]" type="number" min="1" step="any"></label>
        </div>

        <div class="rc-pickers">
          <div>
            <small>优先融入食材（已选 {{ likes.length }} 项）</small>
            <v-autocomplete
              v-model="likes"
              multiple chips closable-chips clearable
              density="compact" variant="outlined" hide-details
              label="选择想融入的食材"
              :items="ingredients.map(i => ({ title: i.name + (i.tail ? ' · 小众' : ''), value: i.id, props: { disabled: dislikes.includes(i.id) } }))"
              item-title="title" item-value="value"
            />
          </div>
          <div>
            <small>严格排除食材（已选 {{ dislikes.length }} 项）</small>
            <v-autocomplete
              v-model="dislikes"
              multiple chips closable-chips clearable
              density="compact" variant="outlined" hide-details
              label="选择忌口或过敏食材"
              :items="ingredients.map(i => ({ title: i.name, value: i.id, props: { disabled: likes.includes(i.id) } }))"
              item-title="title" item-value="value"
            />
          </div>
        </div>

        <div class="rc-actions">
          <button class="rc-btn-primary" type="button" :disabled="generating" @click="runGenerate(false)">
            {{ generating ? '正在精调克重并调用大模型…' : '自动精调克重并生成定制方案 →' }}
          </button>
        </div>

        <template v-if="ragResult">
          <div v-if="ragResult.refined.phase1" class="rc-box">
            <div class="rc-subhead">
              <strong>两阶段贪心优化摘要（TGO-IQD）</strong>
              <em :class="ragResult.refined.passed ? 'ok' : 'warn'">
                阶段一 ×{{ ragResult.refined.phase1.scale_factor }} · 阶段二 {{ ragResult.refined.iterations }} 轮 · MARE {{ ((ragResult.refined.mare ?? 0) * 100).toFixed(1) }}%
              </em>
            </div>
            <p class="rc-tgo-note">
              初始化最大偏差 {{ (ragResult.refined.phase1.max_dev_before * 100).toFixed(1) }}% → 阶段一能量对齐后降至 {{ (ragResult.refined.phase1.max_dev_after * 100).toFixed(1) }}% → 阶段二基于 hasNutriTag 贪心微调后收敛至 <strong>{{ (ragResult.refined.max_deviation * 100).toFixed(1) }}%</strong>。
            </p>
          </div>

          <div class="rc-box">
            <div class="rc-subhead">
              <strong>手动拖动微调食材克重</strong>
              <button class="rc-btn-ghost" type="button" :disabled="generating" @click="runGenerate(true)">按当前克重重算并生成</button>
            </div>
            <div class="rc-gram-rows">
              <div v-for="part in ragResult.refined.ingredients" :key="part.id" class="rc-gram-row">
                <span>{{ part.name }}</span>
                <input v-model.number="manualGrams[part.id]" type="range" min="1" max="300" step="1">
                <input v-model.number="manualGrams[part.id]" class="rc-gram-num" type="number" min="1" step="0.5">
                <small>g</small>
              </div>
            </div>
          </div>

          <div class="rc-box">
            <div class="rc-subhead">
              <strong>六项营养逐项验算</strong>
              <em :class="ragResult.refined.passed ? 'ok' : 'warn'">
                {{ ragResult.refined.passed ? '✓ 六项目标全部达标' : '已尽量逼近（最大偏差 ' + (ragResult.refined.max_deviation * 100).toFixed(1) + '%）' }}
              </em>
            </div>
            <div class="rc-verify-grid">
              <article v-for="k in keys" :key="k">
                <small>{{ summary.nutrients[k] }}</small>
                <strong>{{ fmt(ragResult.refined.nutrition[k]) }}</strong>
                <span>目标 {{ fmt(ragResult.refined.targets[k]) }} · 偏差 {{ fmt((ragResult.refined.deviations[k] ?? 0) * 100) }}%</span>
              </article>
            </div>
          </div>
        </template>
      </div>

      <div class="rc-right">
        <div v-if="!ragResult" class="rc-empty">
          <span>✦</span>
          <h4>等待生成定制食谱</h4>
          <p>设定基础食谱、营养目标与生成模型后，点击左侧“自动精调克重并生成定制方案”，系统会先精确锁定食材用量，再交由大模型输出完整烹饪与饮食建议。</p>
        </div>
        <template v-else>
          <div class="rc-llm-meta">
            <strong>定制食谱方案</strong>
            <span>{{ ragResult.model_used }}</span>
          </div>
          <p class="rc-llm-status">{{ ragResult.llm_status }}</p>
          <div class="rc-output rc-md" v-html="formatMarkdown(ragResult.generated_text)"></div>
          <div class="rc-context-box">
            <h4>生成参考依据（营养知识图谱与验算锁定）</h4>
            <p><strong>基础食谱：</strong>{{ ragResult.rag_context.base_recipe }} · <strong>达标状态：</strong>{{ ragResult.rag_context.target_passed ? '全部达标' : '最接近可行配比' }}</p>
            <ul v-if="ragResult.rag_context.kg_triples.length">
              <li v-for="(line, i) in ragResult.rag_context.kg_triples" :key="i">{{ line }}</li>
            </ul>
            <small v-else>已依据标准食材营养表与精调克重严格生成，数值零篡改。</small>
          </div>
        </template>
      </div>
    </section>
  </div>
</template>

<style scoped>
.rc-page{display:grid;gap:16px}
.rc-eyebrow{margin:0;font-size:11px;font-weight:800;letter-spacing:.15em;color:#493a32}
.rc-header h2{margin:6px 0;font-size:25px;color:#493a32}
.rc-header p{margin:0;color:#78675b;font-size:13.5px;line-height:1.6}
.rc-error{margin:0;padding:11px 14px;border-radius:10px;background:#fdeeee;color:#a53030;border:1px solid #f4c7c7;font-size:13px}
.rc-grid{display:grid;grid-template-columns:1fr 1.05fr;gap:18px;align-items:start;background:#fff;border:1px solid #eadccd;border-radius:18px;padding:20px;box-shadow:0 8px 24px #493a320a}
.rc-left,.rc-right{display:grid;gap:13px}
.rc-controls,.rc-pickers{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.rc-controls label,.rc-field,.rc-target-inputs label,.rc-note-input{display:grid;gap:5px;font-size:12px;font-weight:700;color:#493a32}
.rc-field-label{font-size:12px;font-weight:700;color:#493a32}
.rc-controls select,.rc-target-inputs input,.rc-note-input input{padding:8px 10px;border:1px solid #eadccd;border-radius:9px;background:#fff;font-size:13px;font-weight:400;color:#493a32}
.rc-target-inputs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.rc-pickers small{display:block;margin-bottom:5px;font-size:11.5px;font-weight:700;color:#493a32}
.rc-actions{display:flex;gap:10px}
.rc-btn-primary{border:0;border-radius:10px;background:#a65f46;color:#fff;padding:11px 18px;font-weight:700;font-size:13px;cursor:pointer}
.rc-btn-primary:hover{background:#5b473c}
.rc-btn-primary:disabled{opacity:.55;cursor:not-allowed}
.rc-btn-ghost{border:1px solid #eadccd;border-radius:9px;background:#fff;color:#5b473c;padding:6px 11px;font-weight:700;font-size:12px;cursor:pointer}
.rc-btn-ghost:hover{background:#fbf5ed}
.rc-box{border:1px solid #eadccd;border-radius:12px;padding:13px;background:#fffaf4;display:grid;gap:10px}
.rc-subhead{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.rc-subhead strong{font-size:13px;color:#493a32}
.rc-subhead em{font-style:normal;font-size:12px;font-weight:800;padding:2px 9px;border-radius:999px}
.rc-subhead em.ok{background:#dff2fb;color:#1273a3}
.rc-subhead em.warn{background:#fdebd8;color:#b85b14}
.rc-tgo-note{margin:0;font-size:12px;color:#5b473c;line-height:1.55}
.rc-gram-rows{display:grid;gap:8px}
.rc-gram-row{display:grid;grid-template-columns:88px 1fr 72px 16px;align-items:center;gap:8px;font-size:12.5px}
.rc-gram-row span{font-weight:700;color:#493a32}
.rc-gram-num{padding:4px 7px;border:1px solid #eadccd;border-radius:7px;text-align:right;font-size:12.5px;background:#fff;color:#493a32}
.rc-verify-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.rc-verify-grid article{background:#fff;border:1px solid #fbf5ed;border-radius:10px;padding:9px 10px;display:grid;gap:2px}
.rc-verify-grid small{font-size:11px;color:#78675b}
.rc-verify-grid strong{font-size:17px;color:#493a32}
.rc-verify-grid span{font-size:10.5px;color:#78675b}
.rc-right{border:1px solid #eadccd;border-radius:14px;padding:16px;background:#fffaf4}
.rc-empty{text-align:center;padding:56px 20px;color:#78675b}
.rc-empty span{display:inline-grid;place-items:center;width:48px;height:48px;border-radius:14px;background:#fbf5ed;color:#493a32;font-size:22px;margin-bottom:10px}
.rc-empty h4{margin:0 0 6px;color:#493a32}
.rc-llm-meta{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.rc-llm-meta strong{font-size:15px;color:#493a32}
.rc-llm-meta span{font-size:11.5px;padding:3px 10px;border-radius:999px;background:#fbf5ed;color:#5b473c;font-weight:700}
.rc-llm-status{margin:0;font-size:12px;color:#5b473c;background:#fbf5ed;padding:7px 10px;border-radius:8px}
.rc-output{margin:0;font-family:inherit;font-size:13px;line-height:1.7;color:#493a32;background:#fff;border:1px solid #eadccd;border-radius:12px;padding:14px;max-height:420px;overflow:auto}
.rc-md :deep(h5){margin:10px 0 5px;font-size:13.5px;color:#493a32}
.rc-md :deep(h5:first-child){margin-top:0}
.rc-md :deep(p){margin:0 0 6px}
.rc-md :deep(ul){margin:0 0 8px;padding-left:18px;display:grid;gap:3px}
.rc-context-box{border-top:1px dashed #eadccd;padding-top:10px;font-size:12px;color:#5b473c}
.rc-context-box h4{margin:0 0 6px;font-size:12.5px;color:#493a32}
.rc-context-box p{margin:0 0 6px}
.rc-context-box ul{margin:0;padding-left:18px;display:grid;gap:4px}
@media(max-width:960px){.rc-grid,.rc-controls,.rc-pickers{grid-template-columns:1fr}.rc-target-inputs,.rc-verify-grid{grid-template-columns:repeat(2,1fr)}}
</style>

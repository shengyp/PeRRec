<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api'
import type { DiyAssessment, IngredientRow, NutrientKey, Summary } from '../types'

const props = defineProps<{
  ingredients: IngredientRow[]
  summary: Summary
  nutritionDataset: 'current' | 'demo'
  seedRecipe?: {
    name: string
    servings: number
    parts: { id: string; grams: number }[]
    targets: Partial<Record<NutrientKey, number>>
    nonce: number
  } | null
}>()

const emit = defineEmits<{
  (event: 'assessed', assessment: DiyAssessment): void
  (event: 'open-compare', payload: { assessment: DiyAssessment; recipeId?: string | number }): void
  (event: 'mapping-imported'): void
}>()

const keys: NutrientKey[] = ['energy_kcal', 'protein_g', 'fat_g', 'carbs_g', 'fiber_g', 'sodium_mg']
const defaults: Record<NutrientKey, number> = { energy_kcal: 540, protein_g: 36, fat_g: 18, carbs_g: 55, fiber_g: 8, sodium_mg: 450 }

const parts = ref<{ id: string; grams: number }[]>([])
const requiredIds = ref<string[]>([])
const servings = ref(1)
const recipeName = ref('个性化定制高蛋白低钠碗')
const targets = reactive<Record<NutrientKey, number>>({ ...defaults })
const result = ref<DiyAssessment | null>(null)
const busy = ref(false)
const error = ref('')

// 食材-营养映射表导入与预览状态
const showMappingTable = ref(true)
const importingMap = ref(false)
const mapNotice = ref('')
const mapError = ref('')
const mapFileInput = ref<HTMLInputElement | null>(null)

const fmt = (value: number) => value.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
const totalRecipeGrams = computed(() => parts.value.reduce((s, p) => s + (Number(p.grams) || 0), 0))

function pickDefaultParts(): void {
  const byId = new Set(props.ingredients.map(i => i.id))
  if (byId.has('salmon') && byId.has('kale') && byId.has('quinoa') && byId.has('oil')) {
    recipeName.value = '个性化定制三文鱼羽衣甘蓝藜麦碗'
    parts.value = [
      { id: 'salmon', grams: 125 },
      { id: 'kale', grams: 95 },
      { id: 'quinoa', grams: 165 },
      { id: 'oil', grams: 6 },
    ]
    requiredIds.value = ['salmon', 'kale']
    Object.assign(targets, { energy_kcal: 550, protein_g: 35, fat_g: 22, carbs_g: 46, fiber_g: 8, sodium_mg: 400 })
  } else if (props.ingredients.length >= 3) {
    recipeName.value = '个性化定制均衡营养餐'
    parts.value = [
      { id: props.ingredients[0]!.id, grams: 130 },
      { id: props.ingredients[1]!.id, grams: 120 },
      { id: props.ingredients[2]!.id, grams: 160 },
    ]
    requiredIds.value = [props.ingredients[0]!.id]
  } else if (props.ingredients.length) {
    parts.value = props.ingredients.slice(0, 2).map(i => ({ id: i.id, grams: 120 }))
    requiredIds.value = [props.ingredients[0]!.id]
  }
}

function loadPreset(mode: 'salmon' | 'tofu_spinach'): void {
  const byId = new Set(props.ingredients.map(i => i.id))
  if (mode === 'salmon' && byId.has('salmon') && byId.has('kale') && byId.has('quinoa')) {
    recipeName.value = '个性化定制三文鱼羽衣甘蓝藜麦碗'
    parts.value = [
      { id: 'salmon', grams: 125 },
      { id: 'kale', grams: 95 },
      { id: 'quinoa', grams: 165 },
      ...(byId.has('oil') ? [{ id: 'oil', grams: 6 }] : []),
    ]
    requiredIds.value = ['salmon', 'kale']
    servings.value = 1
    Object.assign(targets, { energy_kcal: 550, protein_g: 35, fat_g: 22, carbs_g: 46, fiber_g: 8, sodium_mg: 400 })
    void assess()
  } else if (mode === 'tofu_spinach' && byId.has('tofu') && byId.has('spinach')) {
    const stapleId = byId.has('brown_rice') ? 'brown_rice' : (byId.has('rice') ? 'rice' : props.ingredients[0]!.id)
    recipeName.value = '菠菜豆腐控脂均衡碗（含相克核验）'
    parts.value = [
      { id: 'tofu', grams: 160 },
      { id: 'spinach', grams: 120 },
      { id: stapleId, grams: 170 },
      ...(byId.has('oil') ? [{ id: 'oil', grams: 6 }] : []),
    ]
    requiredIds.value = ['tofu', 'spinach']
    servings.value = 1
    Object.assign(targets, { energy_kcal: 460, protein_g: 24, fat_g: 15, carbs_g: 50, fiber_g: 6, sodium_mg: 350 })
    void assess()
  }
}

function applySeedRecipe(): void {
  const seed = props.seedRecipe
  if (!seed || !seed.parts.length) return
  const validIds = new Set(props.ingredients.map(i => i.id))
  const cleanParts = seed.parts.filter(p => validIds.has(p.id) && p.grams > 0)
  if (!cleanParts.length) return
  recipeName.value = seed.name || '个性化定制营养食谱'
  servings.value = Math.max(1, Math.round(seed.servings || 1))
  parts.value = cleanParts.map(p => ({ id: p.id, grams: p.grams }))
  requiredIds.value = cleanParts.slice(0, 2).map(p => p.id)
  for (const k of keys) {
    const val = seed.targets[k]
    if (typeof val === 'number' && val > 0) targets[k] = val
  }
  void assess()
}

onMounted(() => {
  if (props.seedRecipe?.parts.length) {
    applySeedRecipe()
  } else {
    pickDefaultParts()
    if (parts.value.length >= 2) void assess()
  }
})

watch(() => props.seedRecipe?.nonce, () => {
  if (props.seedRecipe?.parts.length) applySeedRecipe()
})

function addPart(): void {
  const unused = props.ingredients.find(item => !parts.value.some(part => part.id === item.id))
  if (unused) parts.value.push({ id: unused.id, grams: 100 })
}

function removePart(index: number): void {
  const removed = parts.value[index]
  parts.value.splice(index, 1)
  if (removed) requiredIds.value = requiredIds.value.filter(id => id !== removed.id)
}

function toggleRequired(id: string): void {
  if (requiredIds.value.includes(id)) {
    requiredIds.value = requiredIds.value.filter(x => x !== id)
  } else {
    requiredIds.value = [...requiredIds.value, id]
  }
}

function reset(): void {
  pickDefaultParts()
  servings.value = 1
  error.value = ''
  result.value = null
}

function downloadMappingTemplate(): void {
  const header = '食材编号,食材名称,食材类别,基准计算量(g),能量(kcal),蛋白质(g),脂肪(g),碳水(g),膳食纤维(g),钠(mg)'
  const rows = props.ingredients.map(i =>
    [
      i.id,
      i.name,
      i.category || '常规食材',
      100,
      i.per_100g.energy_kcal,
      i.per_100g.protein_g,
      i.per_100g.fat_g,
      i.per_100g.carbs_g,
      i.per_100g.fiber_g,
      i.per_100g.sodium_mg,
    ].join(','),
  )
  const blob = new Blob(['\ufeff' + [header, ...rows].join('\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '食材营养映射表.csv'
  a.click()
  URL.revokeObjectURL(url)
}

async function onImportMappingFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  importingMap.value = true
  mapNotice.value = ''
  mapError.value = ''
  try {
    const text = await file.text()
    const updated = await api.importIngredientMappingCsv(text, `导入映射表：${file.name}`)
    mapNotice.value = `已成功导入「${file.name}」，当前食材-营养映射表共含 ${updated.ingredient_count} 种可计算食材（统一按每 100 g 可食部折算）。`
    emit('mapping-imported')
  } catch (cause) {
    mapError.value = cause instanceof Error ? cause.message : '食材-营养映射表导入失败'
  } finally {
    importingMap.value = false
    input.value = ''
  }
}

async function assess(): Promise<void> {
  error.value = ''
  if (!parts.value.length || parts.value.some(part => !part.id || !Number.isFinite(part.grams) || part.grams <= 0)) {
    error.value = '请填写有效食材及克数。'
    return
  }
  if (new Set(parts.value.map(part => part.id)).size !== parts.value.length) {
    error.value = '同一种食材只需填写一次。'
    return
  }
  if (!Number.isInteger(servings.value) || servings.value < 1 || keys.some(key => !Number.isFinite(targets[key]) || targets[key] <= 0)) {
    error.value = '份数须为正整数，六项营养目标须大于 0。'
    return
  }
  busy.value = true
  try {
    const res = await api.diyAssess(
      parts.value,
      servings.value,
      { ...targets },
      props.nutritionDataset,
      requiredIds.value,
      recipeName.value.trim() || '个性化定制营养食谱',
    )
    result.value = res
    emit('assessed', res)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '定制食谱计算失败'
  } finally {
    busy.value = false
  }
}

function goCompare(recipeId?: string | number): void {
  if (!result.value) return
  emit('open-compare', { assessment: result.value, recipeId })
}
</script>

<template>
  <div class="diy-page">
    <header class="diy-header">
      <div>
        <p class="diy-eyebrow">CUSTOM RECIPE NUTRITION CALCULATION</p>
        <h2>定制食谱的营养含量计算</h2>
        <p>基于已加载或自定义导入的「食材-营养映射表」，精确核算定制食谱的六维营养含量与目标达成度分数，并结合必选食材与相容/相克规则计算搭配支持分，同时通过营养知识图谱匹配相似标准食谱。</p>
      </div>
      <div class="diy-header-presets">
        <button type="button" class="diy-preset-btn" @click="loadPreset('salmon')">示例 1：三文鱼羽衣甘蓝藜麦碗</button>
        <button type="button" class="diy-preset-btn" @click="loadPreset('tofu_spinach')">示例 2：菠菜豆腐碗（相克核验）</button>
      </div>
    </header>

    <!-- 01 食材-营养映射表导入与预览（默认包含食材及计算基准量） -->
    <section class="diy-card">
      <div class="diy-card-head">
        <div class="diy-title-row">
          <span class="diy-step">01</span>
          <div>
            <h3>食材-营养映射表（默认含可计算食材与每 100 g 计算基准量）</h3>
            <p>当前已加载 <strong>{{ ingredients.length }}</strong> 种食材营养密度数据，默认计算基准量为 <strong>100 g 可食部</strong>；支持导入自定义 CSV 映射表并即时用于克重营养计算。</p>
          </div>
        </div>
        <div class="diy-map-actions">
          <input ref="mapFileInput" type="file" accept=".csv,text/csv" class="diy-hidden-file" @change="onImportMappingFile">
          <button type="button" class="diy-ghost-btn" @click="showMappingTable = !showMappingTable">
            {{ showMappingTable ? '收起映射表' : '展开映射表' }}
          </button>
          <button type="button" class="diy-ghost-btn" @click="downloadMappingTemplate">下载映射表模板 CSV</button>
          <button type="button" class="diy-primary-sm" :disabled="importingMap" @click="mapFileInput?.click()">
            {{ importingMap ? '导入中…' : '↑ 导入食材-营养映射表' }}
          </button>
        </div>
      </div>

      <p v-if="mapNotice" class="diy-alert ok" role="status">{{ mapNotice }}</p>
      <p v-if="mapError" class="diy-alert err" role="alert">{{ mapError }}</p>

      <div v-if="showMappingTable" class="diy-map-table-wrap">
        <table class="diy-table">
          <thead>
            <tr>
              <th>食材名称</th>
              <th>食材类别</th>
              <th>计算基准量</th>
              <th>能量 (kcal)</th>
              <th>蛋白质 (g)</th>
              <th>脂肪 (g)</th>
              <th>碳水 (g)</th>
              <th>膳食纤维 (g)</th>
              <th>钠 (mg)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in ingredients.slice(0, 8)" :key="item.id">
              <td><strong>{{ item.name }}</strong><span v-if="item.tail" class="diy-tail-pill">小众</span></td>
              <td>{{ item.category || '常规食材' }}</td>
              <td><span class="diy-unit-pill">每 100 g</span></td>
              <td>{{ fmt(item.per_100g.energy_kcal) }}</td>
              <td>{{ fmt(item.per_100g.protein_g) }}</td>
              <td>{{ fmt(item.per_100g.fat_g) }}</td>
              <td>{{ fmt(item.per_100g.carbs_g) }}</td>
              <td>{{ fmt(item.per_100g.fiber_g) }}</td>
              <td>{{ fmt(item.per_100g.sodium_mg) }}</td>
            </tr>
          </tbody>
        </table>
        <p class="diy-table-foot">展示前 {{ Math.min(8, ingredients.length) }} 条（共 {{ ingredients.length }} 种映射食材），实际营养值按「食材克重 ÷ 100 g × 单位营养含量 ÷ 份数」精确计算。</p>
      </div>
    </section>

    <!-- 02 定制食谱配方输入与六维营养目标 -->
    <div class="diy-form-grid">
      <section class="diy-card">
        <div class="diy-card-head">
          <div class="diy-title-row">
            <span class="diy-step">02</span>
            <div>
              <h3>定制食谱配方录入</h3>
              <p>选择食材、填写可食部克重，并可勾选“必选食材”纳入支持分核验。</p>
            </div>
          </div>
          <button type="button" class="diy-ghost-btn" @click="addPart">＋ 添加食材</button>
        </div>

        <label class="diy-field">
          <span>定制食谱名称</span>
          <input v-model="recipeName" maxlength="100" placeholder="例如：个性化定制三文鱼羽衣甘蓝藜麦碗">
        </label>

        <div class="diy-part-list">
          <div v-for="(part, index) in parts" :key="index" class="diy-part-row">
            <span class="diy-part-idx">{{ String(index + 1).padStart(2, '0') }}</span>
            <label class="diy-part-ing">
              <span>食材</span>
              <select v-model="part.id">
                <option
                  v-for="item in ingredients"
                  :key="item.id"
                  :value="item.id"
                  :disabled="parts.some((other, i) => i !== index && other.id === item.id)"
                >
                  {{ item.name }}{{ item.tail ? ' · 小众' : '' }}（{{ Math.round(item.per_100g.energy_kcal) }} kcal/100g）
                </option>
              </select>
            </label>
            <label class="diy-part-gram">
              <span>克重 (g)</span>
              <input v-model.number="part.grams" type="number" min="1" max="5000" step="1">
            </label>
            <button
              type="button"
              class="diy-req-btn"
              :class="{ active: requiredIds.includes(part.id) }"
              :title="requiredIds.includes(part.id) ? '已标记为必选食材' : '点击标记为必选食材'"
              @click="toggleRequired(part.id)"
            >{{ requiredIds.includes(part.id) ? '★ 必选' : '☆ 必选' }}</button>
            <button
              type="button"
              class="diy-del-btn"
              :disabled="parts.length < 2"
              :aria-label="'移除第 ' + (index + 1) + ' 种食材'"
              @click="removePart(index)"
            >×</button>
          </div>
        </div>

        <div class="diy-servings-bar">
          <label>
            <span>食谱份数</span>
            <input v-model.number="servings" type="number" min="1" max="100" step="1">
          </label>
          <div class="diy-total-meta">
            <span>总配料克重：<strong>{{ fmt(totalRecipeGrams) }} g</strong></span>
            <span>已选必选食材：<strong>{{ requiredIds.length }} 种</strong></span>
          </div>
        </div>
      </section>

      <section class="diy-card">
        <div class="diy-card-head">
          <div class="diy-title-row">
            <span class="diy-step">03</span>
            <div>
              <h3>每份六维营养目标设定</h3>
              <p>膳食纤维为下限、钠为上限，其余四项按目标值 ±5% 判定达标。</p>
            </div>
          </div>
        </div>

        <div class="diy-target-grid">
          <label v-for="key in keys" :key="key" class="diy-field">
            <span>{{ summary.nutrients[key] }}</span>
            <input v-model.number="targets[key]" type="number" min="0.1" step="any">
          </label>
        </div>

        <div class="diy-actions">
          <button type="button" class="diy-primary-btn" :disabled="busy || !ingredients.length" @click="assess">
            {{ busy ? '正在核算营养与知识图谱匹配…' : '计算营养含量与搭配评分 →' }}
          </button>
          <button type="button" class="diy-ghost-btn" @click="reset">重置配方</button>
        </div>

        <p v-if="error" class="diy-alert err" role="alert">{{ error }}</p>

        <div class="diy-def-box">
          <p><strong>【支持分】定义：</strong>评估定制食谱的食材组合搭配是否合理，综合核验<strong>必选食材是否齐全</strong>、基础膳食结构以及<strong>食材之间的相容 / 相克</strong>关系。</p>
          <p><strong>【营养目标达成度分数】定义：</strong>依据食材-营养映射表精确计算当前食材组合与克重的六维营养值，评估能否满足设定的营养目标。</p>
        </div>
      </section>
    </div>

    <!-- 03 计算结果与知识图谱相似食谱匹配 -->
    <template v-if="result">
      <section class="diy-card diy-result-card">
        <div class="diy-card-head">
          <div class="diy-title-row">
            <span class="diy-step">04</span>
            <div>
              <h3>{{ result.recipe_name }} · 双维评分与营养核算结果</h3>
              <p>{{ result.parts.map(p => `${p.name} ${fmt(p.grams)}g`).join(' ＋ ') }} · {{ result.servings }} 份 · 供能比：蛋白 {{ result.macro_ratio.protein_pct }}% / 脂肪 {{ result.macro_ratio.fat_pct }}% / 碳水 {{ result.macro_ratio.carbs_pct }}%</p>
            </div>
          </div>
          <button
            v-if="result.similar_recipes.length"
            type="button"
            class="diy-primary-sm"
            @click="goCompare(result.similar_recipes[0]!.id)"
          >进入子功能（2）与相似食谱对比 →</button>
        </div>

        <div class="diy-score-grid">
          <article class="diy-score-box">
            <div class="diy-score-top">
              <span>【支持分】食材组合搭配合理性</span>
              <strong>{{ result.evidence.support_score == null ? '—' : fmt(result.evidence.support_score) }}<small> / 100</small></strong>
            </div>
            <div class="diy-bar-track"><i :style="{ width: (result.evidence.support_score ?? 0) + '%' }"></i></div>
            <div class="diy-score-pills">
              <span class="ok">必选食材：{{ result.required_check.all_present ? '全部齐全' : '缺失 ' + result.required_check.missing_names.length + ' 项' }}</span>
              <span class="ok">相容搭配：{{ result.compatibility.compatible_count }} 组</span>
              <span :class="result.compatibility.conflict_count > 0 ? 'warn' : 'ok'">
                相克警示：{{ result.compatibility.conflict_count }} 组
              </span>
            </div>
            <p class="diy-score-desc">{{ result.evidence.note }}</p>
          </article>

          <article class="diy-score-box">
            <div class="diy-score-top">
              <span>【营养目标达成度分数】营养目标满足度</span>
              <strong>{{ fmt(result.nutrition_score) }}<small> / 100</small></strong>
            </div>
            <div class="diy-bar-track nutri"><i :style="{ width: result.nutrition_score + '%' }"></i></div>
            <div class="diy-score-pills">
              <span :class="result.nutrition_passed ? 'ok' : 'info'">
                六项达标：{{ result.checks.filter(c => c.passed).length }} / 6 项
              </span>
              <span class="info">计算基准：每 {{ result.mapping_meta.unit_grams }} g 可食部</span>
            </div>
            <p class="diy-score-desc">{{ result.required_check.summary }}</p>
          </article>
        </div>

        <!-- 六项营养逐项验算 -->
        <div class="diy-check-section">
          <div class="diy-subhead">
            <h4>六维营养含量逐项核算（每份）</h4>
            <span :class="result.nutrition_passed ? 'diy-tag-ok' : 'diy-tag-warn'">
              {{ result.nutrition_passed ? '✓ 六项目标全部达标' : '部分指标需微调克重' }}
            </span>
          </div>
          <div class="diy-check-grid">
            <article v-for="item in result.checks" :key="item.key" class="diy-check-item" :class="{ passed: item.passed }">
              <div class="diy-check-head">
                <span>{{ summary.nutrients[item.key] }}</span>
                <em>{{ item.passed ? '达标' : '未达标' }}</em>
              </div>
              <strong>{{ fmt(item.actual) }}</strong>
              <small>目标 {{ fmt(item.target) }} · 偏差 {{ fmt(item.deviation * 100) }}%</small>
            </article>
          </div>
        </div>

        <!-- 食材相容/相克核验 + 知识图谱相似食谱匹配 -->
        <div class="diy-bottom-grid">
          <div class="diy-subpanel">
            <div class="diy-subhead">
              <h4>食材相容 / 相克核验明细</h4>
              <span>共 {{ result.compatibility.pairs.length }} 组两两配对</span>
            </div>
            <div class="diy-comp-list">
              <div v-for="(pair, idx) in result.compatibility.pairs" :key="idx" class="diy-comp-item" :class="pair.status">
                <div class="diy-comp-top">
                  <strong>{{ pair.first }} ＋ {{ pair.second }}</strong>
                  <em :class="pair.status">{{ pair.label }}</em>
                </div>
                <p>{{ pair.reason }}</p>
                <small>{{ pair.tip }}</small>
              </div>
            </div>
          </div>

          <div class="diy-subpanel">
            <div class="diy-subhead">
              <h4>营养知识图谱匹配的相似 / 相关标准食谱</h4>
              <span>匹配 {{ result.similar_recipes.length }} 道规范食谱 · 点击进入对比</span>
            </div>
            <p class="diy-sub-tip">个性化定制食谱在标准库中通常无完全一致记录，系统通过营养知识图谱食材关联与六维营养向量相似度匹配出最相近的标准食谱：</p>
            <div class="diy-sim-list">
              <div v-for="(sim, idx) in result.similar_recipes" :key="String(sim.id)" class="diy-sim-item">
                <div class="diy-sim-main">
                  <div class="diy-sim-title">
                    <span class="diy-sim-rank">Top {{ idx + 1 }}</span>
                    <strong>{{ sim.name }}</strong>
                    <em class="diy-sim-score">综合相似度 {{ (sim.similarity * 100).toFixed(1) }}%</em>
                  </div>
                  <p class="diy-sim-ings">规范食材：{{ sim.standard_ingredients.map(i => `${i.name} ${i.grams}g`).join(' · ') }}</p>
                  <small class="diy-sim-reason">{{ sim.match_reasons.join(' ｜ ') }}</small>
                </div>
                <button type="button" class="diy-compare-btn" @click="goCompare(sim.id)">选中对比 →</button>
              </div>
            </div>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.diy-page{display:grid;gap:16px}
.diy-header{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
.diy-eyebrow{margin:0;font-size:11px;font-weight:800;letter-spacing:.15em;color:#513440}
.diy-header h2{margin:6px 0;font-size:26px;color:#513440}
.diy-header p{margin:0;color:#513440;font-size:13.5px;line-height:1.6;max-width:780px}
.diy-header-presets{display:flex;gap:8px;flex-wrap:wrap}
.diy-preset-btn{border:1px solid #d8b3c3;background:#fffafb;color:#654552;border-radius:999px;padding:7px 13px;font-size:12px;font-weight:700;cursor:pointer}
.diy-preset-btn:hover{background:#fcf5f7;border-color:#513440}
.diy-card{background:#fff;border:1px solid #efdee5;border-radius:16px;padding:18px 20px;box-shadow:0 8px 24px rgba(40, 34, 28,.05);display:grid;gap:14px}
.diy-card-head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.diy-title-row{display:flex;align-items:flex-start;gap:11px}
.diy-step{width:28px;height:28px;border-radius:8px;background:#fcf5f7;color:#513440;font-weight:800;font-size:12px;display:grid;place-items:center;flex:none;margin-top:2px}
.diy-card-head h3{margin:0;font-size:16px;color:#513440}
.diy-card-head p{margin:3px 0 0;font-size:12.5px;color:#513440;line-height:1.5}
.diy-map-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.diy-hidden-file{display:none}
.diy-primary-btn{border:0;border-radius:10px;background:#a0446b;color:#fff;padding:11px 18px;font-weight:700;font-size:13.5px;cursor:pointer}
.diy-primary-btn:hover:not(:disabled){background:#654552}
.diy-primary-btn:disabled{opacity:.55;cursor:not-allowed}
.diy-primary-sm{border:0;border-radius:9px;background:#a0446b;color:#fff;padding:8px 14px;font-weight:700;font-size:12.5px;cursor:pointer;white-space:nowrap}
.diy-primary-sm:hover:not(:disabled){background:#654552}
.diy-ghost-btn{border:1px solid #efdee5;border-radius:9px;background:#fff;color:#654552;padding:8px 13px;font-weight:700;font-size:12.5px;cursor:pointer;white-space:nowrap}
.diy-ghost-btn:hover{background:#fcf5f7}
.diy-alert{margin:0;padding:10px 13px;border-radius:10px;font-size:12.5px;font-weight:600}
.diy-alert.ok{background:#e7f6fe;color:#0f5d87;border:1px solid #b6dff4}
.diy-alert.err{background:#fdeeee;color:#a53030;border:1px solid #f4c7c7}
.diy-map-table-wrap{overflow-x:auto;border:1px solid #efdee5;border-radius:12px}
.diy-table{width:100%;border-collapse:collapse;font-size:12.5px}
.diy-table th{background:#fffafb;color:#513440;font-weight:700;text-align:left;padding:9px 11px;border-bottom:1px solid #efdee5;white-space:nowrap}
.diy-table td{padding:8px 11px;border-bottom:1px solid #fcf5f7;color:#513440}
.diy-table tr:last-child td{border-bottom:0}
.diy-tail-pill{margin-left:6px;padding:1px 6px;border-radius:999px;background:#fef3c7;color:#92400e;font-size:10.5px;font-weight:700}
.diy-unit-pill{padding:2px 8px;border-radius:999px;background:#fcf5f7;color:#654552;font-weight:700;font-size:11.5px}
.diy-table-foot{margin:0;padding:8px 12px;background:#fffafb;font-size:12px;color:#513440}
.diy-form-grid{display:grid;grid-template-columns:1.15fr .85fr;gap:16px;align-items:start}
.diy-field{display:grid;gap:5px;font-size:12.5px;font-weight:700;color:#513440}
.diy-field input,.diy-part-row select,.diy-part-row input,.diy-servings-bar input{width:100%;padding:8px 10px;border:1px solid #efdee5;border-radius:9px;background:#fff;font-size:13px;color:#513440;font-weight:500;box-sizing:border-box}
.diy-part-list{display:grid;gap:8px}
.diy-part-row{display:grid;grid-template-columns:28px minmax(0,1fr) 96px auto 32px;gap:8px;align-items:end;background:#fffafb;border:1px solid #fcf5f7;border-radius:11px;padding:9px 10px}
.diy-part-idx{font-size:11.5px;font-weight:800;color:#513440;padding-bottom:9px}
.diy-part-ing,.diy-part-gram{display:grid;gap:4px;font-size:11.5px;font-weight:700;color:#513440}
.diy-req-btn{height:36px;padding:0 10px;border-radius:8px;border:1px solid #efdee5;background:#fff;color:#513440;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap}
.diy-req-btn.active{border-color:#513440;background:#fcf5f7;color:#654552}
.diy-del-btn{height:36px;width:32px;border-radius:8px;border:1px solid #f0d0d0;background:#fff;color:#b83838;font-size:18px;cursor:pointer}
.diy-del-btn:disabled{opacity:.35;cursor:not-allowed}
.diy-servings-bar{display:flex;justify-content:space-between;align-items:flex-end;gap:14px;flex-wrap:wrap;padding-top:6px;border-top:1px solid #fcf5f7}
.diy-servings-bar label{display:grid;gap:4px;font-size:12px;font-weight:700;color:#513440;width:110px}
.diy-total-meta{display:flex;gap:16px;font-size:12.5px;color:#513440;padding-bottom:8px}
.diy-total-meta strong{color:#654552}
.diy-target-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.diy-actions{display:flex;gap:10px;flex-wrap:wrap}
.diy-def-box{background:#fffafb;border:1px solid #efdee5;border-radius:11px;padding:11px 13px;display:grid;gap:6px;font-size:12px;color:#513440;line-height:1.55}
.diy-def-box p{margin:0}
.diy-def-box strong{color:#513440}
.diy-score-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.diy-score-box{border:1px solid #efdee5;border-radius:14px;padding:15px 16px;background:#fffafb;display:grid;gap:9px}
.diy-score-top{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.diy-score-top span{font-size:13px;font-weight:800;color:#513440}
.diy-score-top strong{font-size:28px;color:#513440;line-height:1}
.diy-score-top small{font-size:13px;color:#513440;font-weight:600}
.diy-bar-track{height:9px;border-radius:999px;background:#fcf5f7;overflow:hidden}
.diy-bar-track i{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,#513440,#654552)}
.diy-bar-track.nutri i{background:linear-gradient(90deg,#654552,#513440)}
.diy-score-pills{display:flex;gap:6px;flex-wrap:wrap}
.diy-score-pills span{font-size:11.5px;font-weight:700;padding:2px 9px;border-radius:999px}
.diy-score-pills span.ok{background:#e1f4fb;color:#0f5d87}
.diy-score-pills span.info{background:#fcf5f7;color:#513440}
.diy-score-pills span.warn{background:#fee2e2;color:#b91c1c}
.diy-score-desc{margin:0;font-size:12px;color:#513440;line-height:1.5}
.diy-check-section{display:grid;gap:10px}
.diy-subhead{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.diy-subhead h4{margin:0;font-size:14px;color:#513440}
.diy-subhead span{font-size:12px;color:#513440;font-weight:600}
.diy-tag-ok{background:#fcf5f7;color:#654552!important;padding:3px 10px;border-radius:999px;font-weight:700}
.diy-tag-warn{background:#fef3c7;color:#92400e!important;padding:3px 10px;border-radius:999px;font-weight:700}
.diy-check-grid{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px}
.diy-check-item{border:1px solid #efdee5;border-radius:11px;padding:11px;background:#fffafb;display:grid;gap:4px}
.diy-check-item.passed{border-color:#9ed0eb;background:#f0f9fe}
.diy-check-head{display:flex;justify-content:space-between;align-items:center;gap:4px;font-size:11.5px;font-weight:700;color:#513440}
.diy-check-head em{font-style:normal;padding:1px 6px;border-radius:999px;font-size:10.5px;background:#fef3c7;color:#92400e}
.diy-check-item.passed .diy-check-head em{background:#1688c0;color:#fff}
.diy-check-item strong{font-size:19px;color:#000}
.diy-check-item small{font-size:11px;color:#513440}
.diy-bottom-grid{display:grid;grid-template-columns:.9fr 1.1fr;gap:14px;align-items:start}
.diy-subpanel{border:1px solid #efdee5;border-radius:13px;padding:14px;background:#fffafb;display:grid;gap:10px}
.diy-sub-tip{margin:0;font-size:12px;color:#513440;line-height:1.5}
.diy-comp-list,.diy-sim-list{display:grid;gap:8px}
.diy-comp-item{border:1px solid #efdee5;border-radius:10px;padding:10px 12px;background:#fff;display:grid;gap:4px}
.diy-comp-item.conflict{border-color:#f5b5b5;background:#fff5f5}
.diy-comp-item.caution{border-color:#f5d599;background:#fffbf0}
.diy-comp-item.compatible{border-color:#b5ddf2;background:#f5fbff}
.diy-comp-top{display:flex;justify-content:space-between;align-items:center;gap:8px}
.diy-comp-top strong{font-size:13px;color:#000}
.diy-comp-top em{font-style:normal;font-size:11px;font-weight:800;padding:2px 8px;border-radius:999px}
.diy-comp-top em.compatible{background:#dff2fc;color:#0f5d87}
.diy-comp-top em.conflict{background:#fee2e2;color:#b91c1c}
.diy-comp-top em.caution{background:#fef3c7;color:#92400e}
.diy-comp-top em.neutral{background:#fcf5f7;color:#513440}
.diy-comp-item p{margin:0;font-size:12px;color:#513440;line-height:1.45}
.diy-comp-item small{font-size:11.5px;color:#513440}
.diy-sim-item{display:flex;justify-content:space-between;align-items:center;gap:12px;border:1px solid #efdee5;border-radius:11px;padding:11px 12px;background:#fff}
.diy-sim-item:hover{border-color:#513440;background:#fffafb}
.diy-sim-main{display:grid;gap:4px;min-width:0}
.diy-sim-title{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.diy-sim-rank{padding:2px 7px;border-radius:6px;background:#a0446b;color:#fff;font-size:11px;font-weight:800}
.diy-sim-title strong{font-size:13.5px;color:#000}
.diy-sim-score{font-style:normal;font-size:11.5px;font-weight:700;padding:2px 8px;border-radius:999px;background:#fcf5f7;color:#654552}
.diy-sim-ings{margin:0;font-size:12px;color:#513440;font-weight:600}
.diy-sim-reason{font-size:11.5px;color:#513440}
.diy-compare-btn{border:1px solid #513440;border-radius:8px;background:#fffafb;color:#654552;padding:7px 11px;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap;flex:none}
.diy-compare-btn:hover{background:#a0446b;color:#fff}
@media(max-width:1080px){.diy-form-grid,.diy-score-grid,.diy-bottom-grid{grid-template-columns:1fr}.diy-check-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:720px){.diy-check-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.diy-part-row{grid-template-columns:1fr}}
</style>

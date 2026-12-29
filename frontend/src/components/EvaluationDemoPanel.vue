<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import type { DiyAssessment, DiySimilarRecipe, IngredientRow, NutrientKey, Summary } from '../types'

const props = defineProps<{
  summary: Summary
  ingredients: IngredientRow[]
  nutritionDataset: 'current' | 'demo'
  assessment: DiyAssessment | null
  initialRecipeId?: string | number | null
}>()

const emit = defineEmits<{
  (event: 'back-to-calc'): void
  (event: 'assessed', assessment: DiyAssessment): void
}>()

const localAssessment = ref<DiyAssessment | null>(props.assessment)
const selectedId = ref<string | number | null>(props.initialRecipeId ?? null)
const loading = ref(false)
const error = ref('')

const fmt = (value: number | null | undefined) =>
  value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: 2 })

const activeAssessment = computed(() => props.assessment ?? localAssessment.value)
const similarRecipes = computed<DiySimilarRecipe[]>(() => activeAssessment.value?.similar_recipes ?? [])
const selectedSimilar = computed<DiySimilarRecipe | null>(() => {
  if (!similarRecipes.value.length) return null
  if (selectedId.value != null) {
    const hit = similarRecipes.value.find(r => String(r.id) === String(selectedId.value))
    if (hit) return hit
  }
  return similarRecipes.value[0] ?? null
})

const customPassedCount = computed(() =>
  activeAssessment.value ? activeAssessment.value.checks.filter(c => c.passed).length : 0,
)

function barWidth(val: number, otherVal: number, targetVal: number): string {
  const maxRef = Math.max(val, otherVal, targetVal, 1) * 1.15
  return Math.min(100, Math.max(4, Math.round((val / maxRef) * 100))) + '%'
}

function signedDelta(val: number, unit = ''): string {
  const prefix = val > 0 ? '+' : ''
  return `${prefix}${val.toFixed(1)}${unit}`
}

async function ensureDefaultAssessment(): Promise<void> {
  if (props.assessment) {
    localAssessment.value = props.assessment
    if (props.initialRecipeId != null) {
      selectedId.value = props.initialRecipeId
    } else if (props.assessment.similar_recipes.length) {
      selectedId.value = props.assessment.similar_recipes[0]!.id
    }
    return
  }
  if (!props.ingredients.length) return
  loading.value = true
  error.value = ''
  try {
    const byId = new Set(props.ingredients.map(i => i.id))
    const defaultParts =
      byId.has('salmon') && byId.has('kale') && byId.has('quinoa')
        ? [
            { id: 'salmon', grams: 125 },
            { id: 'kale', grams: 95 },
            { id: 'quinoa', grams: 165 },
            ...(byId.has('oil') ? [{ id: 'oil', grams: 6 }] : []),
          ]
        : props.ingredients.slice(0, 3).map(i => ({ id: i.id, grams: 130 }))
    const targets: Record<NutrientKey, number> = {
      energy_kcal: 550, protein_g: 35, fat_g: 22, carbs_g: 46, fiber_g: 8, sodium_mg: 400,
    }
    const res = await api.diyAssess(
      defaultParts,
      1,
      targets,
      props.nutritionDataset,
      defaultParts.slice(0, 2).map(p => p.id),
      '个性化定制三文鱼羽衣甘蓝藜麦碗',
    )
    localAssessment.value = res
    selectedId.value = res.similar_recipes[0]?.id ?? null
    emit('assessed', res)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '加载定制食谱对比数据失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => { void ensureDefaultAssessment() })

watch(() => props.assessment, next => {
  if (next) {
    localAssessment.value = next
    if (!next.similar_recipes.some(r => String(r.id) === String(selectedId.value))) {
      selectedId.value = next.similar_recipes[0]?.id ?? null
    }
  }
})

watch(() => props.initialRecipeId, next => {
  if (next != null) selectedId.value = next
})
</script>

<template>
  <div class="cmp-page">
    <header class="cmp-header">
      <div>
        <p class="cmp-eyebrow">KG SIMILAR RECIPE MATCHING &amp; COMPLETE COMPARISON</p>
        <h2>定制食谱与相似 / 相关食谱对比分析</h2>
        <p>针对个性化定制食谱在标准库中无现成记录的特点，先通过营养知识图谱匹配相似标准食谱，选中后展示其规范食材搭配与营养元素克重配比，并输出完整的六维营养与搭配合理性对比分析结果。</p>
      </div>
      <button type="button" class="cmp-ghost-btn" @click="emit('back-to-calc')">← 返回修改定制食谱</button>
    </header>

    <p v-if="error" class="cmp-error" role="alert">{{ error }}</p>
    <div v-if="loading" class="cmp-loading">正在通过营养知识图谱匹配相似标准食谱并生成完整对比分析…</div>

    <template v-else-if="activeAssessment">
      <!-- 01 当前定制食谱 + 营养知识图谱匹配相似食谱选择卡片 -->
      <section class="cmp-card">
        <div class="cmp-card-head">
          <div class="cmp-title-row">
            <span class="cmp-step">01</span>
            <div>
              <h3>营养知识图谱匹配相似 / 相关标准食谱（点击卡片切换对比对象）</h3>
              <p>当前待对比定制食谱：<strong>{{ activeAssessment.recipe_name }}</strong>（{{ activeAssessment.parts.map(p => `${p.name} ${fmt(p.grams)}g`).join(' ＋ ') }}）</p>
            </div>
          </div>
          <span class="cmp-badge">已匹配 {{ similarRecipes.length }} 道相似规范食谱</span>
        </div>

        <div v-if="similarRecipes.length" class="cmp-sim-grid">
          <button
            v-for="(item, idx) in similarRecipes"
            :key="String(item.id)"
            type="button"
            class="cmp-sim-card"
            :class="{ active: selectedSimilar && String(selectedSimilar.id) === String(item.id) }"
            @click="selectedId = item.id"
          >
            <span class="cmp-sim-top">
              <strong>Top {{ idx + 1 }} · {{ item.name }}</strong>
              <em>相似度 {{ (item.similarity * 100).toFixed(1) }}%</em>
            </span>
            <span class="cmp-sim-meta">
              食材重合 {{ item.overlap }}/{{ item.ingredient_count }} · 图谱关联 {{ (item.kg_similarity * 100).toFixed(0) }}% · 营养相似 {{ (item.nutrition_similarity * 100).toFixed(0) }}%
            </span>
            <small>{{ item.match_reasons[0] || '营养知识图谱多维匹配' }}</small>
          </button>
        </div>
        <p v-else class="cmp-empty">当前食谱库暂无可对比的标准食谱，请先在营养数据管理中导入食谱表。</p>
      </section>

      <!-- 02 选中相似食谱的规范食材搭配与营养元素克重配比 -->
      <template v-if="selectedSimilar">
        <section class="cmp-card">
          <div class="cmp-card-head">
            <div class="cmp-title-row">
              <span class="cmp-step">02</span>
              <div>
                <h3>已选相似标准食谱「{{ selectedSimilar.name }}」：规范食材搭配与营养元素克重配比</h3>
                <p>{{ selectedSimilar.match_reasons.join(' ｜ ') }}</p>
              </div>
            </div>
            <span class="cmp-badge">单份规范配比</span>
          </div>

          <div class="cmp-std-grid">
            <div class="cmp-std-box">
              <h4>规范食材搭配与克重配比</h4>
              <table class="cmp-table">
                <thead>
                  <tr>
                    <th>规范食材</th>
                    <th>食材类别</th>
                    <th>规范克重 (g)</th>
                    <th>重量占比</th>
                    <th>与定制食谱关系</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="ing in selectedSimilar.standard_ingredients" :key="ing.id">
                    <td><strong>{{ ing.name }}</strong></td>
                    <td>{{ ing.category }}</td>
                    <td><strong>{{ fmt(ing.grams) }} g</strong></td>
                    <td>{{ ing.share_pct }}%</td>
                    <td>
                      <span :class="ing.is_shared ? 'cmp-pill-ok' : 'cmp-pill-ref'">
                        {{ ing.is_shared ? '共同核心食材' : '标准规范推荐' }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="cmp-std-box">
              <h4>规范营养元素克重配比（每份）</h4>
              <div class="cmp-std-nutri-grid">
                <article v-for="diff in selectedSimilar.comparison.nutrient_diffs" :key="diff.key">
                  <small>{{ summary.nutrients[diff.key] }}</small>
                  <strong>{{ fmt(diff.standard_val) }}</strong>
                </article>
              </div>
              <div class="cmp-macro-bar-wrap">
                <div class="cmp-macro-labels">
                  <span>蛋白质供能 {{ selectedSimilar.standard_macro_ratio.protein_pct }}%</span>
                  <span>脂肪供能 {{ selectedSimilar.standard_macro_ratio.fat_pct }}%</span>
                  <span>碳水供能 {{ selectedSimilar.standard_macro_ratio.carbs_pct }}%</span>
                </div>
                <div class="cmp-macro-track">
                  <i class="p" :style="{ width: selectedSimilar.standard_macro_ratio.protein_pct + '%' }"></i>
                  <i class="f" :style="{ width: selectedSimilar.standard_macro_ratio.fat_pct + '%' }"></i>
                  <i class="c" :style="{ width: selectedSimilar.standard_macro_ratio.carbs_pct + '%' }"></i>
                </div>
              </div>
            </div>
          </div>
        </section>

        <!-- 03 完整对比分析结果（双维评分 + 六维完整对照表与进度条 + 差异与建议） -->
        <section class="cmp-card cmp-complete-section">
          <div class="cmp-card-head">
            <div class="cmp-title-row">
              <span class="cmp-step">03</span>
              <div>
                <h3>完整对比分析结果：{{ activeAssessment.recipe_name }} vs {{ selectedSimilar.name }}</h3>
                <p>从搭配支持分、营养目标达成度、六维营养元素克重及食材结构四个层面给出完整定量对照与调整建议。</p>
              </div>
            </div>
            <span class="cmp-badge ok">完整定量对比报告</span>
          </div>

          <!-- A. 四维核心指标对照卡 -->
          <div class="cmp-kpi-grid">
            <article class="cmp-kpi-card">
              <small>【支持分】搭配合理性</small>
              <div class="cmp-kpi-vals">
                <span>定制 <b>{{ fmt(activeAssessment.evidence.support_score) }}</b></span>
                <em>vs</em>
                <span>标准 <b>{{ fmt(selectedSimilar.standard_support_score) }}</b></span>
              </div>
              <span class="cmp-kpi-diff" :class="(activeAssessment.evidence.support_score ?? 0) >= selectedSimilar.standard_support_score ? 'pos' : 'neg'">
                差值 {{ signedDelta((activeAssessment.evidence.support_score ?? 0) - selectedSimilar.standard_support_score, ' 分') }}
              </span>
            </article>

            <article class="cmp-kpi-card">
              <small>【营养目标达成度分数】</small>
              <div class="cmp-kpi-vals">
                <span>定制 <b>{{ fmt(activeAssessment.nutrition_score) }}</b></span>
                <em>vs</em>
                <span>标准 <b>{{ fmt(selectedSimilar.standard_nutrition_score) }}</b></span>
              </div>
              <span class="cmp-kpi-diff" :class="activeAssessment.nutrition_score >= selectedSimilar.standard_nutrition_score ? 'pos' : 'neg'">
                差值 {{ signedDelta(activeAssessment.nutrition_score - selectedSimilar.standard_nutrition_score, ' 分') }}
              </span>
            </article>

            <article class="cmp-kpi-card">
              <small>六项营养达标项数</small>
              <div class="cmp-kpi-vals">
                <span>定制 <b>{{ customPassedCount }} / 6</b></span>
                <em>vs</em>
                <span>标准 <b>{{ selectedSimilar.standard_passed_count }} / 6</b></span>
              </div>
              <span class="cmp-kpi-diff pos">
                {{ customPassedCount >= selectedSimilar.standard_passed_count ? '定制达标项数占优或持平' : '标准食谱达标项数更多' }}
              </span>
            </article>

            <article class="cmp-kpi-card">
              <small>综合图谱相似度与结构</small>
              <div class="cmp-kpi-vals">
                <span>相似度 <b>{{ (selectedSimilar.similarity * 100).toFixed(1) }}%</b></span>
              </div>
              <span class="cmp-kpi-diff pos">
                共享 {{ selectedSimilar.shared_ingredients.length }} 种核心食材 · 相克警示 {{ activeAssessment.compatibility.conflict_count }} 组
              </span>
            </article>
          </div>

          <!-- B. 六维营养元素完整对照表与可视化进度条 -->
          <div class="cmp-table-wrap">
            <table class="cmp-table cmp-diff-table">
              <thead>
                <tr>
                  <th>营养维度</th>
                  <th>营养目标</th>
                  <th>我的定制食谱</th>
                  <th>相似标准食谱（{{ selectedSimilar.name }}）</th>
                  <th>直观对比条（蓝：定制 / 灰蓝：标准）</th>
                  <th>差值 Δ（相对变化）</th>
                  <th>达标状态</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in selectedSimilar.comparison.nutrient_diffs" :key="row.key">
                  <td><strong>{{ summary.nutrients[row.key] }}</strong></td>
                  <td>{{ fmt(row.target_val) }}</td>
                  <td><strong class="cmp-val-custom">{{ fmt(row.custom_val) }}</strong></td>
                  <td>{{ fmt(row.standard_val) }}</td>
                  <td class="cmp-bar-cell">
                    <div class="cmp-dual-bars">
                      <span class="cmp-track"><i class="custom" :style="{ width: barWidth(row.custom_val, row.standard_val, row.target_val) }"></i></span>
                      <span class="cmp-track"><i class="std" :style="{ width: barWidth(row.standard_val, row.custom_val, row.target_val) }"></i></span>
                    </div>
                  </td>
                  <td>
                    <span class="cmp-delta-pill" :class="Math.abs(row.pct_diff) <= 10 ? 'close' : (row.delta > 0 ? 'up' : 'down')">
                      {{ signedDelta(row.delta) }}（{{ row.pct_diff > 0 ? '+' : '' }}{{ row.pct_diff }}%）
                    </span>
                  </td>
                  <td>
                    <span :class="row.custom_passed ? 'cmp-pill-ok' : 'cmp-pill-warn'">定制{{ row.custom_passed ? '达标' : '未达标' }}</span>
                    <span :class="row.standard_passed ? 'cmp-pill-ref' : 'cmp-pill-muted'">标准{{ row.standard_passed ? '达标' : '未达标' }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- C. 食材结构差异与完整调整建议 -->
          <div class="cmp-bottom-grid">
            <div class="cmp-diff-box">
              <h4>食材结构差异对照</h4>
              <div class="cmp-ing-groups">
                <div>
                  <span>共同核心食材（{{ selectedSimilar.shared_ingredients.length }} 种）</span>
                  <p>{{ selectedSimilar.shared_ingredients.join('、') || '无直接重名（由图谱同类食材映射）' }}</p>
                </div>
                <div>
                  <span>定制食谱独有食材（{{ selectedSimilar.comparison.custom_only_ingredients.length }} 种）</span>
                  <p>{{ selectedSimilar.comparison.custom_only_ingredients.join('、') || '无' }}</p>
                </div>
                <div>
                  <span>相似标准食谱规范补充（{{ selectedSimilar.comparison.standard_only_ingredients.length }} 种）</span>
                  <p>{{ selectedSimilar.comparison.standard_only_ingredients.join('、') || '无' }}</p>
                </div>
              </div>
            </div>

            <div class="cmp-diff-box">
              <h4>对比结论与克重优化建议</h4>
              <ul class="cmp-sugg-list">
                <li v-for="(tip, idx) in selectedSimilar.comparison.suggestions" :key="idx">{{ tip }}</li>
              </ul>
            </div>
          </div>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.cmp-page{display:grid;gap:16px}
.cmp-header{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
.cmp-eyebrow{margin:0;font-size:11px;font-weight:800;letter-spacing:.15em;color:#513440}
.cmp-header h2{margin:6px 0;font-size:26px;color:#513440}
.cmp-header p{margin:0;color:#513440;font-size:13.5px;line-height:1.6;max-width:820px}
.cmp-ghost-btn{border:1px solid #efdee5;border-radius:9px;background:#fff;color:#654552;padding:8px 14px;font-weight:700;font-size:12.5px;cursor:pointer;white-space:nowrap}
.cmp-ghost-btn:hover{background:#fcf5f7}
.cmp-error{margin:0;padding:10px 14px;border-radius:10px;background:#fdeeee;color:#a53030;border:1px solid #f4c7c7;font-size:13px}
.cmp-loading{padding:36px;text-align:center;color:#513440;background:#fff;border:1px solid #efdee5;border-radius:16px}
.cmp-card{background:#fff;border:1px solid #efdee5;border-radius:16px;padding:18px 20px;box-shadow:0 8px 24px rgba(40, 34, 28,.05);display:grid;gap:14px}
.cmp-card-head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.cmp-title-row{display:flex;align-items:flex-start;gap:11px}
.cmp-step{width:28px;height:28px;border-radius:8px;background:#fcf5f7;color:#513440;font-weight:800;font-size:12px;display:grid;place-items:center;flex:none;margin-top:2px}
.cmp-card-head h3{margin:0;font-size:16px;color:#513440}
.cmp-card-head p{margin:3px 0 0;font-size:12.5px;color:#513440}
.cmp-badge{padding:4px 11px;border-radius:999px;background:#fcf5f7;color:#654552;font-size:12px;font-weight:700;white-space:nowrap}
.cmp-badge.ok{background:#1688c0;color:#fff}
.cmp-sim-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.cmp-sim-card{display:grid;gap:5px;text-align:left;padding:12px 13px;border-radius:12px;border:1.5px solid #efdee5;background:#fff;cursor:pointer;transition:all .14s;align-content:start}
.cmp-sim-card:hover{border-color:#947986;background:#fffafb}
.cmp-sim-card.active{border-color:#513440;background:#fcf5f7;box-shadow:0 4px 12px rgba(40, 34, 28,.14)}
.cmp-sim-top{display:flex;justify-content:space-between;align-items:center;gap:6px}
.cmp-sim-top strong{font-size:13.5px;color:#000}
.cmp-sim-top em{font-style:normal;padding:2px 8px;border-radius:999px;background:#fcf5f7;color:#654552;font-size:11px;font-weight:700;white-space:nowrap}
.cmp-sim-card.active .cmp-sim-top em{background:#a0446b;color:#fff}
.cmp-sim-meta{font-size:12px;color:#513440;font-weight:700}
.cmp-sim-card small{font-size:11.5px;color:#513440;line-height:1.45}
.cmp-std-grid{display:grid;grid-template-columns:1.15fr .85fr;gap:14px;align-items:start}
.cmp-std-box{border:1px solid #efdee5;border-radius:12px;padding:13px 14px;background:#fffafb;display:grid;gap:10px}
.cmp-std-box h4{margin:0;font-size:13.5px;color:#513440}
.cmp-table-wrap{overflow-x:auto;border:1px solid #efdee5;border-radius:12px}
.cmp-table{width:100%;border-collapse:collapse;font-size:12.5px}
.cmp-table th{background:#fffafb;color:#513440;font-weight:700;text-align:left;padding:9px 10px;border-bottom:1px solid #efdee5;white-space:nowrap}
.cmp-table td{padding:9px 10px;border-bottom:1px solid #fcf5f7;color:#513440;vertical-align:middle}
.cmp-table tr:last-child td{border-bottom:0}
.cmp-std-nutri-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.cmp-std-nutri-grid article{background:#fff;border:1px solid #efdee5;border-radius:10px;padding:9px 10px;display:grid;gap:2px}
.cmp-std-nutri-grid small{font-size:11px;color:#513440;font-weight:700}
.cmp-std-nutri-grid strong{font-size:16px;color:#000}
.cmp-macro-bar-wrap{display:grid;gap:6px;padding-top:4px}
.cmp-macro-labels{display:flex;justify-content:space-between;font-size:11.5px;font-weight:700;color:#513440;flex-wrap:wrap;gap:6px}
.cmp-macro-track{height:10px;border-radius:999px;overflow:hidden;display:flex;background:#fcf5f7}
.cmp-macro-track i.p{background:#a0446b}
.cmp-macro-track i.f{background:#f59e0b}
.cmp-macro-track i.c{background:#654552}
.cmp-kpi-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.cmp-kpi-card{border:1px solid #efdee5;border-radius:12px;padding:12px 13px;background:#fffafb;display:grid;gap:6px}
.cmp-kpi-card small{font-size:11.5px;font-weight:700;color:#513440}
.cmp-kpi-vals{display:flex;align-items:baseline;gap:8px;font-size:13px;color:#513440;flex-wrap:wrap}
.cmp-kpi-vals b{font-size:19px;color:#000}
.cmp-kpi-vals em{font-style:normal;font-size:11px;color:#654552;font-weight:700}
.cmp-kpi-diff{font-size:11.5px;font-weight:700}
.cmp-kpi-diff.pos{color:#654552}
.cmp-kpi-diff.neg{color:#b45309}
.cmp-val-custom{color:#654552;font-size:13.5px}
.cmp-bar-cell{min-width:170px}
.cmp-dual-bars{display:grid;gap:5px}
.cmp-track{display:block;height:7px;border-radius:999px;background:#fcf5f7;overflow:hidden}
.cmp-track i{display:block;height:100%;border-radius:999px}
.cmp-track i.custom{background:#a0446b}
.cmp-track i.std{background:#947986}
.cmp-delta-pill{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11.5px;font-weight:700;white-space:nowrap}
.cmp-delta-pill.close{background:#fcf5f7;color:#654552}
.cmp-delta-pill.up{background:#fef3c7;color:#92400e}
.cmp-delta-pill.down{background:#fcf5f7;color:#513440}
.cmp-pill-ok,.cmp-pill-warn,.cmp-pill-ref,.cmp-pill-muted{display:inline-block;padding:2px 7px;border-radius:999px;font-size:11px;font-weight:700;margin-right:4px;white-space:nowrap}
.cmp-pill-ok{background:#fcf5f7;color:#654552}
.cmp-pill-warn{background:#fee2e2;color:#b91c1c}
.cmp-pill-ref{background:#fcf5f7;color:#513440}
.cmp-pill-muted{background:#fcf5f7;color:#654552}
.cmp-bottom-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.cmp-diff-box{border:1px solid #efdee5;border-radius:12px;padding:13px 15px;background:#fffafb;display:grid;gap:10px}
.cmp-diff-box h4{margin:0;font-size:13.5px;color:#513440}
.cmp-ing-groups{display:grid;gap:8px}
.cmp-ing-groups span{display:block;font-size:11.5px;font-weight:700;color:#654552}
.cmp-ing-groups p{margin:2px 0 0;font-size:12.5px;color:#513440}
.cmp-sugg-list{margin:0;padding-left:18px;display:grid;gap:6px;font-size:12.5px;color:#513440;line-height:1.55}
.cmp-empty{margin:0;font-size:13px;color:#513440}
@media(max-width:1080px){.cmp-sim-grid{grid-template-columns:1fr 1fr}.cmp-std-grid,.cmp-bottom-grid{grid-template-columns:1fr}.cmp-kpi-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:720px){.cmp-sim-grid,.cmp-kpi-grid{grid-template-columns:1fr}}
</style>

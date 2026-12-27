<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from './api'
import ChatPanel from './components/ChatPanel.vue'
import LoginPage from './components/LoginPage.vue'
import DataPanel from './components/DataPanel.vue'
import DiyPanel from './components/DiyPanel.vue'
import KgDataPanel from './components/KgDataPanel.vue'
import LinkPredictionPanel from './components/LinkPredictionPanel.vue'
import KgExplorePanel from './components/KgExplorePanel.vue'
import ModelCenterPanel from './components/ModelCenterPanel.vue'
import RecipePredictionPanel from './components/RecipePredictionPanel.vue'
import EvaluationDemoPanel from './components/EvaluationDemoPanel.vue'
import CardSelect, { type CardSelectOption } from './components/CardSelect.vue'
import type { DiyAssessment, IngredientRow, NutrientKey, NutritionDatasetOption, Summary, User } from './types'

export interface CustomizeSeed {
  name: string
  servings: number
  parts: { id: string; grams: number }[]
  targets: Partial<Record<NutrientKey, number>>
  nonce: number
}

type ModuleId = 'models' | 'data' | 'task' | 'diy' | 'qa'
type SectionId = 'modelcenter' | 'linktasks' | 'recipepred' | 'kg' | 'kgviz' | 'data' | 'chat' | 'diy' | 'evaluation'
interface ModuleItem {
  id: ModuleId
  number: string
  title: string
  english: string
  description: string
  focus: string[]
  sections: { id: SectionId; label: string; description: string }[]
}
const modules: ModuleItem[] = [
  {
    id: 'models', number: '01', title: '营养大模型中心', english: 'NUTRITION LLM CENTER',
    description: '统一接入和管理云端 API 模型、营养领域专用模型与本地部署模型，为个性化食谱推荐与问答提供支撑。',
    focus: ['API 模型', '营养领域模型', '本地部署模型'],
    sections: [
      { id: 'modelcenter', label: '模型管理', description: '添加、编辑与删除大语言模型配置' },
    ],
  },
  {
    id: 'data', number: '02', title: '营养食谱知识管理', english: 'NUTRITION KNOWLEDGE MANAGEMENT',
    description: '管理营养知识四元组、食材营养成分表与知识图谱可视化探索，为推荐和问答提供可追溯知识依据。',
    focus: ['用户营养知识管理', '营养数据管理', '知识图谱可视化'],
    sections: [
      { id: 'kg', label: '用户营养知识管理', description: '上传格式检查、四元组数据集管理与统计查询' },
      { id: 'data', label: '营养数据管理', description: '导入营养表、食谱组成与查验 USDA 营养源目录' },
      { id: 'kgviz', label: '知识图谱可视化', description: '探索营养知识图谱的 1–2 跳实体关联分析' },
    ],
  },
  {
    id: 'task', number: '03', title: '个性化营养食谱推荐', english: 'PERSONALIZED RECIPE RECOMMENDATION',
    description: '结合用户画像、营养约束与营养知识图谱小众食材搭配推理，输出可解释的 Top-K 个性化食谱推荐与关系图。',
    focus: ['个性化食谱推荐', '食材搭配预测', '关系图依据'],
    sections: [
      { id: 'linktasks', label: '食材搭配预测', description: '加载营养食谱数据集与 UKG 图谱推理模型，在测试集上执行食材搭配预测与食谱补全任务' },
      { id: 'recipepred', label: '个性化食谱推荐', description: '四步统一流程：区间化需求解析、食谱检索匹配（Top-3）与两阶段贪心克重生成' },
    ],
  },
  {
    id: 'diy', number: '04', title: '个性化营养食谱定制', english: 'PERSONALIZED RECIPE CUSTOMIZATION',
    description: '支持导入食材-营养映射表进行定制食谱的营养含量与搭配合理性计算，并通过营养知识图谱匹配相似规范食谱开展完整对比分析。',
    focus: ['定制食谱营养计算', '相似食谱对比分析'],
    sections: [
      { id: 'diy', label: '定制食谱营养计算', description: '导入食材-营养映射表，核算六维营养目标达成度、必选食材完整性及食材相容/相克支持分' },
      { id: 'evaluation', label: '相似食谱对比分析', description: '基于营养知识图谱匹配相似标准食谱，核查规范食材搭配、营养克重配比并输出完整对比分析' },
    ],
  },
  {
    id: 'qa', number: '05', title: '个性化营养食谱问答', english: 'PERSONALIZED NUTRITION QA',
    description: '选用营养大模型中心配置的模型（默认 DeepSeek 或本地营养大模型），开展带知识图谱与食谱依据的多轮问答。',
    focus: ['发起对话', '自由切换模型', '查看依据'],
    sections: [
      { id: 'chat', label: '个性化营养食谱问答', description: '选择模型并管理多轮营养对话' },
    ],
  },
]
const user = ref<User | null>(null)
const loading = ref(true)
const error = ref('')
const summary = ref<Summary | null>(null)
const nutritionOptions = ref<NutritionDatasetOption[]>([])
const nutritionDataset = ref<'current' | 'demo'>('demo')
const nutritionSections = new Set<SectionId>(['recipepred', 'diy', 'evaluation'])
const ingredients = ref<IngredientRow[]>([])
const activeModule = ref<ModuleId>('models')
const activeSection = ref<SectionId>('modelcenter')
const recommendPairSeed = ref<{ first: string; second: string; nonce: number } | null>(null)
const customizeSeed = ref<CustomizeSeed | null>(null)
const latestCustomAssessment = ref<DiyAssessment | null>(null)
const selectedCompareRecipeId = ref<string | number | null>(null)
const current = computed(() => modules.find(item => item.id === activeModule.value)!)
const nutritionDatasetCardOptions = computed<CardSelectOption[]>(() =>
  nutritionOptions.value.map(item => ({
    value: item.id,
    label: item.name,
    badge: item.is_demo ? '默认' : '已导入',
  })),
)
const evidenceSourceOptions: CardSelectOption[] = [
  { value: 'local_kg', label: '营养食谱库与知识图谱', badge: '默认' },
]

async function selectNutritionDataset(val: string | number): Promise<void> {
  const value = String(val)
  if (value !== 'current' && value !== 'demo') return
  nutritionDataset.value = value
  error.value = ''
  try { await loadWorkspace() }
  catch (cause) { error.value = cause instanceof Error ? cause.message : '营养数据集切换失败' }
}
async function refreshAfterImport(): Promise<void> {
  nutritionOptions.value = await api.nutritionDatasets()
  nutritionDataset.value = nutritionOptions.value.some(item => item.id === 'current') ? 'current' : 'demo'
  await loadWorkspace()
}
function retry(): void { window.location.reload() }
async function signedIn(account: User): Promise<void> {
  user.value = account
  error.value = ''
  try {
    nutritionOptions.value = await api.nutritionDatasets()
    nutritionDataset.value = nutritionOptions.value.some(item => item.id === 'current') ? 'current' : 'demo'
    await loadWorkspace()
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '页面加载失败' }
}
async function signOut(): Promise<void> {
  try {
    await api.logout()
    user.value = null
    summary.value = null
    nutritionOptions.value = []
    error.value = ''
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '退出失败' }
}
function activate(id: ModuleId): void {
  activeModule.value = id
  activeSection.value = modules.find(item => item.id === id)!.sections[0]!.id
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
function selectSection(id: SectionId): void { activeSection.value = id }
function openGraph(): void {
  activeModule.value = 'data'
  activeSection.value = 'kgviz'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
function recommendFromPair(payload: { first: string; second: string }): void {
  recommendPairSeed.value = {
    first: payload.first,
    second: payload.second,
    nonce: Date.now(),
  }
  activeModule.value = 'task'
  activeSection.value = 'recipepred'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
function openCustomizeWithRecipe(seed: Omit<CustomizeSeed, 'nonce'>): void {
  customizeSeed.value = { ...seed, nonce: Date.now() }
  activeModule.value = 'diy'
  activeSection.value = 'diy'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
function onCustomAssessed(assessment: DiyAssessment): void {
  latestCustomAssessment.value = assessment
  if (assessment.similar_recipes?.length && selectedCompareRecipeId.value == null) {
    selectedCompareRecipeId.value = assessment.similar_recipes[0]!.id
  }
}
function openSimilarCompare(payload: { assessment: DiyAssessment; recipeId?: string | number }): void {
  latestCustomAssessment.value = payload.assessment
  selectedCompareRecipeId.value = payload.recipeId ?? payload.assessment.similar_recipes?.[0]?.id ?? null
  activeModule.value = 'diy'
  activeSection.value = 'evaluation'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
async function loadWorkspace(): Promise<void> {
  const [newSummary, newIngredients] = await Promise.all([api.summary(nutritionDataset.value), api.ingredients(nutritionDataset.value)])
  summary.value = newSummary
  ingredients.value = newIngredients
}
onMounted(async () => {
  try {
    const account = await api.me()
    if (account.username === 'guest') await api.logout()
    else await signedIn(account)
  } catch { user.value = null }
  finally { loading.value = false }
})
</script>

<template>
  <v-app>
    <div v-if="loading" class="loading-page">正在打开营养食谱研究门户…</div>
    <LoginPage v-else-if="!user" @authenticated="signedIn" />
    <div v-else-if="!summary" class="loading-page">页面暂时无法打开。{{ error }} <button @click="retry">重试</button></div>
    <div v-else class="portal-layout" :data-module="activeModule">
      <header class="portal-header">
        <div class="portal-width portal-header-inner">
          <button class="portal-brand" @click="activate('models')" aria-label="返回营养大模型中心"><span class="portal-brand-mark">✦</span><span><strong>NutriGraph</strong><small>个性化营养食谱推荐系统</small></span></button>
          <nav class="portal-nav" aria-label="主要功能">
            <v-btn v-for="item in modules" :key="item.id" variant="text" :class="{active:activeModule===item.id}" @click="activate(item.id)">{{ item.title }}</v-btn>
          </nav>
          <div class="portal-account"><span class="portal-account-avatar">{{ user.username.slice(0, 1).toUpperCase() }}</span><span class="portal-account-name" :title="user.username">{{ user.username }}</span><button class="portal-signout" type="button" @click="signOut">退出</button></div>
        </div>
      </header>

      <main class="portal-main">
        <div class="portal-width portal-body" :class="{'portal-body-chat':activeModule==='qa'}">
          <div v-if="error" class="global-error">{{ error }}</div>
          <nav v-if="current.sections.length > 1" class="portal-section-nav" aria-label="本模块功能">
            <button v-for="item in current.sections" :key="item.id" class="portal-subtab" :class="{active:activeSection===item.id}" @click="selectSection(item.id)">{{ item.label }}</button>
          </nav>
          <div v-if="nutritionSections.has(activeSection)" class="dataset-context portal-dataset-context">
            <div class="portal-ds-item">
              <span class="portal-ds-label">营养计算数据集</span>
              <CardSelect
                :model-value="nutritionDataset"
                :options="nutritionDatasetCardOptions"
                variant="pills"
                aria-label="选择营养计算数据集"
                @update:model-value="selectNutritionDataset"
              />
            </div>
            <div v-if="activeSection==='diy'" class="portal-ds-item">
              <span class="portal-ds-label">食谱证据来源</span>
              <CardSelect model-value="local_kg" :options="evidenceSourceOptions" variant="pills" aria-label="食谱证据来源" />
            </div>
            <p>{{ activeSection==='diy' ? '营养值由标准营养表精确计算，搭配依据同步检索系统食谱库与营养知识图谱。' : '本模块按所选营养数据集与用户营养知识图谱进行需求解析、食谱匹配与克重验算。' }}</p>
          </div>
          <div id="module-content" class="portal-content" :key="activeSection + '-' + nutritionDataset">
            <ModelCenterPanel v-if="activeSection==='modelcenter'" @open-qa="activate('qa')" />
            <KgDataPanel v-else-if="activeSection==='kg'" @open-graph="openGraph" />
            <DataPanel v-else-if="activeSection==='data'" :summary="summary" @changed="refreshAfterImport" />
            <KgExplorePanel v-else-if="activeSection==='kgviz'" @open-upload="activate('data')" />
            <EvaluationDemoPanel v-else-if="activeSection==='evaluation'" :summary="summary" :ingredients="ingredients" :nutrition-dataset="nutritionDataset" :assessment="latestCustomAssessment" :initial-recipe-id="selectedCompareRecipeId" @back-to-calc="selectSection('diy')" @assessed="onCustomAssessed" />
            <LinkPredictionPanel v-else-if="activeSection==='linktasks'" @open-upload="activate('data')" @open-graph="openGraph" @recommend-pair="recommendFromPair" />
            <RecipePredictionPanel v-else-if="activeSection==='recipepred'" :nutrition-dataset="nutritionDataset" :summary="summary" :ingredients="ingredients" :seed-pair="recommendPairSeed" @open-diy-customize="openCustomizeWithRecipe" />
            <ChatPanel v-else-if="activeSection==='chat'" @open-models="activate('models')" />
            <DiyPanel v-else-if="activeSection==='diy'" :nutrition-dataset="nutritionDataset" :summary="summary" :ingredients="ingredients" :seed-recipe="customizeSeed" @assessed="onCustomAssessed" @open-compare="openSimilarCompare" @mapping-imported="refreshAfterImport" />
          </div>
        </div>
      </main>
    </div>
  </v-app>
</template>

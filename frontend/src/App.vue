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
import RecipeCustomizePanel, { type AiCustomizeSeed } from './components/RecipeCustomizePanel.vue'
import RecipePredictionPanel from './components/RecipePredictionPanel.vue'
import EvaluationDemoPanel from './components/EvaluationDemoPanel.vue'
import type { IngredientRow, NutrientKey, NutritionDatasetOption, Summary, User } from './types'

export interface CustomizeSeed {
  name: string
  servings: number
  parts: { id: string; grams: number }[]
  targets: Partial<Record<NutrientKey, number>>
  nonce: number
}

type ModuleId = 'models' | 'data' | 'task' | 'diy' | 'qa'
type SectionId = 'modelcenter' | 'linktasks' | 'recipepred' | 'aicustom' | 'kg' | 'kgviz' | 'data' | 'chat' | 'diy' | 'evaluation'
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
    id: 'models', number: '01', title: '大模型中心', english: 'LLM MODEL CENTER',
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
    description: '结合用户画像、营养约束与营养知识图谱长尾搭配推理，输出可解释的 Top-K 个性化食谱推荐与关系图。',
    focus: ['个性化食谱推荐', '食材搭配预测', '关系图依据'],
    sections: [
      { id: 'recipepred', label: '个性化食谱推荐', description: '设定饮食画像与营养目标，结合知识图谱长尾补全推荐食谱' },
      { id: 'linktasks', label: '食材搭配预测', description: '基于营养知识图谱发现潜在食材搭配并一键带入推荐' },
    ],
  },
  {
    id: 'diy', number: '04', title: '个性化营养食谱定制', english: 'PERSONALIZED RECIPE CUSTOMIZATION',
    description: '支持按营养目标精调食材克重并由大模型生成定制方案，以及自拟食谱的搭配证据与达标评分。',
    focus: ['智能克重与AI定制', '自拟配方评分', '效果对比'],
    sections: [
      { id: 'aicustom', label: '智能克重与AI定制', description: '自动或手动调整食材克重并调用大模型生成定制方案' },
      { id: 'diy', label: '自拟配方评分评估', description: '自由组合食材与用量，核验搭配依据与六项营养达标分' },
      { id: 'evaluation', label: '食谱效果对比', description: '比较引入营养知识补偿前后的综合指标' },
    ],
  },
  {
    id: 'qa', number: '05', title: '个性化营养食谱问答', english: 'PERSONALIZED NUTRITION QA',
    description: '选用大模型中心配置的模型（默认 DeepSeek 或本地营养大模型），开展带知识图谱与食谱依据的多轮问答。',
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
const nutritionSections = new Set<SectionId>(['recipepred', 'aicustom', 'diy', 'evaluation'])
const ingredients = ref<IngredientRow[]>([])
const activeModule = ref<ModuleId>('models')
const activeSection = ref<SectionId>('modelcenter')
const recommendPairSeed = ref<{ first: string; second: string; nonce: number } | null>(null)
const aiCustomizeSeed = ref<AiCustomizeSeed | null>(null)
const customizeSeed = ref<CustomizeSeed | null>(null)
const current = computed(() => modules.find(item => item.id === activeModule.value)!)

async function changeNutritionDataset(event: Event): Promise<void> {
  const value = (event.target as HTMLSelectElement).value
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
function openAiCustomize(seed: Omit<AiCustomizeSeed, 'nonce'>): void {
  aiCustomizeSeed.value = { ...seed, nonce: Date.now() }
  activeModule.value = 'diy'
  activeSection.value = 'aicustom'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
function openCustomizeWithRecipe(seed: Omit<CustomizeSeed, 'nonce'>): void {
  customizeSeed.value = { ...seed, nonce: Date.now() }
  activeModule.value = 'diy'
  activeSection.value = 'diy'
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
          <button class="portal-brand" @click="activate('models')" aria-label="返回大模型中心"><span class="portal-brand-mark">✦</span><span><strong>NutriGraph</strong><small>个性化营养食谱推荐系统</small></span></button>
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
            <label>营养计算数据集<select :value="nutritionDataset" @change="changeNutritionDataset"><option v-for="item in nutritionOptions" :key="item.id" :value="item.id">{{ item.name }}{{ item.is_demo ? ' · 默认' : '' }}</option></select></label>
            <label v-if="activeSection==='diy'">食谱证据来源<select value="local_kg"><option value="local_kg">营养食谱库与知识图谱 · 默认</option></select></label>
            <p>{{ activeSection==='diy' ? '营养值由标准营养表精确计算，搭配依据同步检索系统食谱库与营养知识图谱。' : '本模块按所选营养数据集与用户营养知识图谱进行需求解析、食谱匹配与克重验算。' }}</p>
          </div>
          <div id="module-content" class="portal-content" :key="activeSection + '-' + nutritionDataset">
            <ModelCenterPanel v-if="activeSection==='modelcenter'" @open-qa="activate('qa')" />
            <KgDataPanel v-else-if="activeSection==='kg'" @open-graph="openGraph" />
            <DataPanel v-else-if="activeSection==='data'" :summary="summary" @changed="refreshAfterImport" />
            <KgExplorePanel v-else-if="activeSection==='kgviz'" @open-upload="activate('data')" />
            <EvaluationDemoPanel v-else-if="activeSection==='evaluation'" />
            <LinkPredictionPanel v-else-if="activeSection==='linktasks'" @open-upload="activate('data')" @open-graph="openGraph" @recommend-pair="recommendFromPair" />
            <RecipePredictionPanel v-else-if="activeSection==='recipepred'" :nutrition-dataset="nutritionDataset" :summary="summary" :ingredients="ingredients" :seed-pair="recommendPairSeed" @open-ai-customize="openAiCustomize" @open-diy-customize="openCustomizeWithRecipe" />
            <RecipeCustomizePanel v-else-if="activeSection==='aicustom'" :nutrition-dataset="nutritionDataset" :summary="summary" :ingredients="ingredients" :seed="aiCustomizeSeed" />
            <ChatPanel v-else-if="activeSection==='chat'" @open-models="activate('models')" />
            <DiyPanel :nutrition-dataset="nutritionDataset" v-else-if="activeSection==='diy'" :summary="summary" :ingredients="ingredients" :seed-recipe="customizeSeed" />
          </div>
        </div>
      </main>
    </div>
  </v-app>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { ImportData, NutritionTableResponse, Summary } from '../types'

defineProps<{ summary: Summary }>()
const emit = defineEmits<{ changed: [] }>()

const message = ref('')
const isError = ref(false)
const busy = ref(false)
const importMode = ref<'single' | 'pair'>('single')

const tableFile = ref<File | null>(null)
const tableCsvText = ref('')
const parsedColumns = ref<string[]>([])
const parsedRowCount = ref(0)
const parsedPreviewRows = ref<Record<string, string>[]>([])

const ingredientCsv = ref<File | null>(null)
const recipeCsv = ref<File | null>(null)
const source = ref('营养食谱多列表整理')

const tableData = ref<NutritionTableResponse | null>(null)
const loadingTable = ref(true)
const listTab = ref<'recipes' | 'ingredients'>('recipes')
const listSearch = ref('')

const COL_LABELS: Record<string, string> = {
  recipe_id: '食谱编号',
  recipe_name: '食谱名称',
  servings: '份数',
  ingredient_id: '食材编号',
  ingredient_name: '食材名称',
  category: '食材类别',
  grams: '克重(g)',
  energy_kcal: '能量(kcal)',
  protein_g: '蛋白质(g)',
  fat_g: '脂肪(g)',
  carbs_g: '碳水(g)',
  fiber_g: '膳食纤维(g)',
  sodium_mg: '钠(mg)',
}

const filteredRecipes = computed(() => {
  const kw = listSearch.value.trim().toLowerCase()
  const list = tableData.value?.recipes ?? []
  if (!kw) return list
  return list.filter(r =>
    r.name.toLowerCase().includes(kw)
    || r.id.toLowerCase().includes(kw)
    || r.ingredients.some(p => p.name.toLowerCase().includes(kw) || p.category.toLowerCase().includes(kw)),
  )
})

const filteredIngredients = computed(() => {
  const kw = listSearch.value.trim().toLowerCase()
  const list = tableData.value?.ingredients ?? []
  if (!kw) return list
  return list.filter(i =>
    i.name.toLowerCase().includes(kw)
    || i.id.toLowerCase().includes(kw)
    || i.category.toLowerCase().includes(kw),
  )
})

async function loadTable(): Promise<void> {
  loadingTable.value = true
  try {
    tableData.value = await api.nutritionTable('current')
  } catch {
    /* ignore */
  } finally {
    loadingTable.value = false
  }
}

onMounted(loadTable)

function parseCsvLinesPreview(text: string): { headers: string[]; rows: Record<string, string>[]; total: number } {
  const lines = text.replace(/^\uFEFF/, '').split(/\r?\n/).map(l => l.trim()).filter(Boolean)
  if (!lines.length) return { headers: [], rows: [], total: 0 }
  const headers = lines[0].split(',').map(s => s.trim())
  const rows: Record<string, string>[] = []
  for (let i = 1; i < Math.min(lines.length, 6); i++) {
    const cells = lines[i].split(',').map(s => s.trim())
    const row: Record<string, string> = {}
    headers.forEach((h, idx) => { row[h] = cells[idx] ?? '' })
    rows.push(row)
  }
  return { headers, rows, total: Math.max(0, lines.length - 1) }
}

async function selectTableFile(event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0] ?? null
  tableFile.value = file
  tableCsvText.value = ''
  parsedColumns.value = []
  parsedRowCount.value = 0
  parsedPreviewRows.value = []
  message.value = ''
  isError.value = false
  if (!file) return
  const text = await file.text()
  tableCsvText.value = text
  const preview = parseCsvLinesPreview(text)
  parsedColumns.value = preview.headers
  parsedRowCount.value = preview.total
  parsedPreviewRows.value = preview.rows
}

function selectIngredient(event: Event): void { ingredientCsv.value = (event.target as HTMLInputElement).files?.[0] ?? null }
function selectRecipe(event: Event): void { recipeCsv.value = (event.target as HTMLInputElement).files?.[0] ?? null }

async function importSingleTable(): Promise<void> {
  if (!tableFile.value || !tableCsvText.value.trim()) {
    isError.value = true
    message.value = '请先选择要解析导入的营养食谱多列表 CSV 文件。'
    return
  }
  busy.value = true
  isError.value = false
  try {
    const res = await api.importRecipeTableCsv(tableCsvText.value, source.value.trim() || '营养食谱多列表导入')
    emit('changed')
    await loadTable()
    listTab.value = 'recipes'
    message.value = `多列营养食谱表解析并导入成功：共入库 ${res.recipe_count} 道食谱、${res.ingredient_count} 种食材，下方列表已刷新。`
  } catch (error) {
    isError.value = true
    message.value = `导入失败：${error instanceof Error ? error.message : '未知错误'}`
  } finally {
    busy.value = false
  }
}

async function importPairCsv(): Promise<void> {
  if (!ingredientCsv.value || !recipeCsv.value) {
    isError.value = true
    message.value = '请同时选择食材营养表与食谱组成表两张 CSV。'
    return
  }
  busy.value = true
  isError.value = false
  try {
    const res = await api.importCsv(await ingredientCsv.value.text(), await recipeCsv.value.text(), source.value)
    emit('changed')
    await loadTable()
    listTab.value = 'recipes'
    message.value = `双表 CSV 导入成功：共入库 ${res.recipe_count} 道食谱、${res.ingredient_count} 种食材。`
  } catch (error) {
    isError.value = true
    message.value = `导入失败：${error instanceof Error ? error.message : '未知错误'}`
  } finally {
    busy.value = false
  }
}

async function importFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  busy.value = true
  isError.value = false
  try {
    const data: unknown = JSON.parse(await file.text())
    const res = await api.importData(data as ImportData)
    emit('changed')
    await loadTable()
    message.value = `JSON 数据导入成功：共 ${res.recipe_count} 道食谱、${res.ingredient_count} 种食材。`
  } catch (error) {
    isError.value = true
    message.value = `导入失败：${error instanceof Error ? error.message : '未知错误'}`
  } finally {
    busy.value = false
    input.value = ''
  }
}

async function reset(): Promise<void> {
  busy.value = true
  isError.value = false
  try {
    await api.reset()
    emit('changed')
    await loadTable()
    message.value = '已恢复默认营养食谱计算数据，下方列表已刷新。'
  } catch (error) {
    isError.value = true
    message.value = error instanceof Error ? error.message : '恢复失败'
  } finally {
    busy.value = false
  }
}

function downloadMultiColTemplate(): void {
  const csv = [
    '\uFEFFrecipe_id,recipe_name,servings,ingredient_id,ingredient_name,category,grams,energy_kcal,protein_g,fat_g,carbs_g,fiber_g,sodium_mg',
    'r1,鸡胸肉西兰花藜麦碗,1,chicken,鸡胸肉,禽肉蛋白,150,165,31.0,3.6,0.0,0.0,74',
    'r1,鸡胸肉西兰花藜麦碗,1,broccoli,西兰花,绿叶蔬菜,120,34,2.8,0.4,6.6,2.6,33',
    'r1,鸡胸肉西兰花藜麦碗,1,quinoa,藜麦,全谷物,140,120,4.4,1.9,21.3,2.8,7',
    'r2,豆腐菠菜菌菇汤,1,tofu,北豆腐,豆制品,160,116,12.2,4.8,4.2,0.5,7',
    'r2,豆腐菠菜菌菇汤,1,spinach,菠菜,绿叶蔬菜,120,23,2.9,0.4,3.6,2.2,79',
  ].join('\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = '营养食谱多列表模板.csv'
  link.click()
  URL.revokeObjectURL(url)
}

function fmt(val: number): string {
  return Number.isFinite(val) ? (Math.round(val * 10) / 10).toString() : '0'
}
</script>

<template>
  <div class="nd-page">
    <header class="nd-header">
      <div>
        <p class="nd-eyebrow">NUTRITION DATA MANAGEMENT</p>
        <h2>营养数据管理</h2>
        <p>面向营养食谱表的多列字段解析与入库管理，导入后实时展示食谱六维营养明细与食材每 100 g 营养成分列表。</p>
      </div>
      <div class="nd-head-actions">
        <button class="nd-light-btn" type="button" @click="downloadMultiColTemplate">下载多列营养食谱 CSV 模板</button>
        <label class="nd-light-btn nd-upload-lbl">
          导入 JSON 数据
          <input type="file" accept=".json,application/json" :disabled="busy" @change="importFile">
        </label>
        <button class="nd-light-btn" type="button" :disabled="busy" @click="reset">恢复默认数据</button>
      </div>
    </header>

    <div class="nd-stats">
      <article>
        <span>当前食谱总数</span>
        <strong>{{ tableData?.recipes.length ?? summary.recipe_count }}</strong>
        <small>含完整食材克重与六维营养核算</small>
      </article>
      <article>
        <span>标准食材总数</span>
        <strong>{{ tableData?.ingredients.length ?? summary.ingredient_count }}</strong>
        <small>每 100 g 可食部六项营养密度</small>
      </article>
      <article>
        <span>小众食材数</span>
        <strong>{{ summary.tail_count }}</strong>
        <small>食谱出现频次 ≤ {{ summary.tail_threshold }}</small>
      </article>
      <article>
        <span>多列解析维度</span>
        <strong>13 列</strong>
        <small>食谱/食材/类别/克重 + 六项营养</small>
      </article>
    </div>

    <p v-if="message" class="nd-alert" :class="isError ? 'err' : 'ok'" role="status">{{ message }}</p>

    <!-- 区块 01：营养食谱表多列数据解析与导入 -->
    <section class="nd-card">
      <div class="nd-card-head">
        <div class="nd-title-row">
          <span class="nd-step">01</span>
          <div>
            <h3>营养食谱表多列解析与导入</h3>
            <p>支持直接上传单张包含食谱、食材、类别、克重及六项营养指标的多列 CSV 表，自动拆解映射并写入营养计算库。</p>
          </div>
        </div>
        <div class="nd-mode-switch" role="tablist" aria-label="导入方式切换">
          <button type="button" :class="{ active: importMode === 'single' }" @click="importMode = 'single'">多列营养食谱表（推荐）</button>
          <button type="button" :class="{ active: importMode === 'pair' }" @click="importMode = 'pair'">双表配对导入</button>
        </div>
      </div>

      <template v-if="importMode === 'single'">
        <div class="nd-upload-grid">
          <label class="nd-dropzone" for="nd-table-file">
            <input id="nd-table-file" type="file" accept=".csv,text/csv" :disabled="busy" @change="selectTableFile">
            <span class="nd-upload-icon">↑</span>
            <strong>{{ tableFile ? tableFile.name : '选择多列营养食谱表 CSV 文件' }}</strong>
            <small>{{ tableFile ? `已读取 ${parsedColumns.length} 列 · ${parsedRowCount} 行明细记录` : '支持中/英文列名（食谱名称、份数、食材名称、类别、克重、能量、蛋白质、脂肪、碳水、膳食纤维、钠）' }}</small>
          </label>
          <div class="nd-upload-side">
            <label>
              <span>数据来源说明</span>
              <input v-model="source" maxlength="300" placeholder="例如：营养食谱多列表整理 / 膳食营养成分表">
            </label>
            <div class="nd-col-hint">
              <b>支持自动解析的 13 个标准列：</b>
              <span>食谱编号 · 食谱名称 · 份数 · 食材编号 · 食材名称 · 食材类别 · 克重(g) · 能量(kcal) · 蛋白质(g) · 脂肪(g) · 碳水(g) · 膳食纤维(g) · 钠(mg)</span>
            </div>
            <button class="nd-primary-btn" type="button" :disabled="busy || !tableFile" @click="importSingleTable">
              {{ busy ? '正在解析导入…' : '解析多列数据并导入列表 →' }}
            </button>
          </div>
        </div>

        <!-- 选择文件后的多列解析预览 -->
        <div v-if="parsedColumns.length" class="nd-parse-preview">
          <div class="nd-parse-head">
            <strong>✓ 已解析表头（共 {{ parsedColumns.length }} 列 · {{ parsedRowCount }} 条明细行）</strong>
            <div class="nd-col-badges">
              <span v-for="col in parsedColumns" :key="col">{{ COL_LABELS[col] || col }}</span>
            </div>
          </div>
          <div v-if="parsedPreviewRows.length" class="nd-table-wrap">
            <table class="nd-table nd-table-compact">
              <thead>
                <tr>
                  <th v-for="col in parsedColumns" :key="col">{{ COL_LABELS[col] || col }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, idx) in parsedPreviewRows" :key="idx">
                  <td v-for="col in parsedColumns" :key="col">{{ row[col] }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <template v-else>
        <div class="nd-pair-grid">
          <label>
            <span>食材每 100 g 营养表 CSV</span>
            <input type="file" accept=".csv,text/csv" :disabled="busy" @change="selectIngredient">
            <small>{{ ingredientCsv?.name ?? '尚未选择文件' }}</small>
          </label>
          <label>
            <span>食谱组成克重表 CSV</span>
            <input type="file" accept=".csv,text/csv" :disabled="busy" @change="selectRecipe">
            <small>{{ recipeCsv?.name ?? '尚未选择文件' }}</small>
          </label>
          <label>
            <span>数据来源说明</span>
            <input v-model="source" maxlength="300">
          </label>
        </div>
        <button class="nd-primary-btn" type="button" :disabled="busy" @click="importPairCsv">
          {{ busy ? '正在导入…' : '导入两张配对 CSV 表 →' }}
        </button>
      </template>
    </section>

    <!-- 区块 02：导入后的营养食谱与食材成分列表展示 -->
    <section class="nd-card">
      <div class="nd-list-top">
        <div class="nd-title-row">
          <span class="nd-step">02</span>
          <div>
            <h3>已导入营养食谱与食材成分列表</h3>
            <p>按食谱与食材两个维度展示解析入库后的结构化多列数据，支持实时关键词检索与六项营养数值核对。</p>
          </div>
        </div>
        <div class="nd-list-controls">
          <div class="nd-list-tabs" role="tablist">
            <button type="button" :class="{ active: listTab === 'recipes' }" @click="listTab = 'recipes'">
              营养食谱列表（{{ tableData?.recipes.length ?? 0 }}）
            </button>
            <button type="button" :class="{ active: listTab === 'ingredients' }" @click="listTab = 'ingredients'">
              食材营养成分表（{{ tableData?.ingredients.length ?? 0 }}）
            </button>
          </div>
          <input v-model="listSearch" class="nd-search" placeholder="搜索食谱名、食材名或类别" aria-label="检索已导入营养数据">
        </div>
      </div>

      <div v-if="loadingTable" class="nd-loading">正在读取已导入营养食谱数据列表…</div>

      <!-- 列表视图 A：营养食谱明细列表 -->
      <div v-else-if="listTab === 'recipes'" class="nd-table-wrap">
        <table class="nd-table">
          <thead>
            <tr>
              <th>编号</th>
              <th>食谱名称</th>
              <th>份数</th>
              <th>解析食材组成与克重</th>
              <th>能量 (kcal)</th>
              <th>蛋白质 (g)</th>
              <th>脂肪 (g)</th>
              <th>碳水 (g)</th>
              <th>膳食纤维 (g)</th>
              <th>钠 (mg)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in filteredRecipes" :key="r.id">
              <td class="nd-num">{{ r.id }}</td>
              <td><strong>{{ r.name }}</strong><small>总重 {{ r.total_grams }} g</small></td>
              <td class="nd-num">{{ r.servings }} 份</td>
              <td>
                <div class="nd-ing-pills">
                  <span v-for="p in r.ingredients" :key="p.id">{{ p.name }} {{ p.grams }}g</span>
                </div>
              </td>
              <td class="nd-num"><b>{{ fmt(r.nutrition.energy_kcal) }}</b></td>
              <td class="nd-num"><b>{{ fmt(r.nutrition.protein_g) }}</b></td>
              <td class="nd-num">{{ fmt(r.nutrition.fat_g) }}</td>
              <td class="nd-num">{{ fmt(r.nutrition.carbs_g) }}</td>
              <td class="nd-num">{{ fmt(r.nutrition.fiber_g) }}</td>
              <td class="nd-num">{{ fmt(r.nutrition.sodium_mg) }}</td>
            </tr>
            <tr v-if="!filteredRecipes.length">
              <td colspan="10" class="nd-empty">暂无匹配的营养食谱记录，可在上方导入营养食谱多列表 CSV。</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 列表视图 B：食材每 100g 营养成分表 -->
      <div v-else class="nd-table-wrap">
        <table class="nd-table">
          <thead>
            <tr>
              <th>食材编号</th>
              <th>食材名称</th>
              <th>食材类别</th>
              <th>食谱频次</th>
              <th>能量 (kcal)</th>
              <th>蛋白质 (g)</th>
              <th>脂肪 (g)</th>
              <th>碳水 (g)</th>
              <th>膳食纤维 (g)</th>
              <th>钠 (mg)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="ing in filteredIngredients" :key="ing.id">
              <td class="nd-num">{{ ing.id }}</td>
              <td><strong>{{ ing.name }}</strong></td>
              <td><span class="nd-cat-tag">{{ ing.category }}</span></td>
              <td class="nd-num">{{ ing.frequency }} 道<em v-if="ing.tail" class="nd-tail-tag">小众</em></td>
              <td class="nd-num"><b>{{ fmt(ing.per_100g.energy_kcal) }}</b></td>
              <td class="nd-num"><b>{{ fmt(ing.per_100g.protein_g) }}</b></td>
              <td class="nd-num">{{ fmt(ing.per_100g.fat_g) }}</td>
              <td class="nd-num">{{ fmt(ing.per_100g.carbs_g) }}</td>
              <td class="nd-num">{{ fmt(ing.per_100g.fiber_g) }}</td>
              <td class="nd-num">{{ fmt(ing.per_100g.sodium_mg) }}</td>
            </tr>
            <tr v-if="!filteredIngredients.length">
              <td colspan="10" class="nd-empty">暂无匹配的食材营养成分记录。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.nd-page{display:grid;gap:18px;color:#27473b}
.nd-header{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
.nd-eyebrow{margin:0;font-size:11px;font-weight:800;letter-spacing:.16em;color:#27473b}
.nd-header h2{margin:6px 0 6px;font-size:26px;color:#27473b}
.nd-header p{margin:0;font-size:13.5px;color:#27473b}
.nd-head-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.nd-light-btn{border:1px solid #dce5d7;border-radius:10px;background:#fff;color:#385749;padding:9px 14px;font-size:13px;font-weight:700;cursor:pointer;display:inline-flex;align-items:center;gap:6px}
.nd-light-btn:hover{background:#f8f8f0}
.nd-upload-lbl{position:relative;overflow:hidden}
.nd-upload-lbl input{position:absolute;inset:0;opacity:0;cursor:pointer}
.nd-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.nd-stats article{background:#fff;border:1px solid #dce5d7;border-radius:14px;padding:16px 18px;display:grid;gap:4px;position:relative;overflow:hidden}
.nd-stats article::before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:#245c48}
.nd-stats span{font-size:12.5px;font-weight:700;color:#27473b}
.nd-stats strong{font-size:28px;color:#000000;line-height:1.15}
.nd-stats small{font-size:12px;color:#27473b}
.nd-alert{margin:0;padding:11px 14px;border-radius:10px;font-size:13px;font-weight:600}
.nd-alert.ok{background:#e7f4fb;color:#0f5d87;border:1px solid #bce0f3}
.nd-alert.err{background:#fdeeee;color:#a53030;border:1px solid #f4c7c7}
.nd-card{background:#fff;border:1px solid #dce5d7;border-radius:16px;padding:22px;display:grid;gap:16px;box-shadow:0 8px 24px #27473b0a}
.nd-card-head,.nd-list-top{display:flex;justify-content:space-between;align-items:flex-start;gap:14px;flex-wrap:wrap}
.nd-title-row{display:flex;align-items:flex-start;gap:12px}
.nd-step{display:inline-grid;place-items:center;min-width:34px;height:34px;border-radius:10px;background:#f8f8f0;color:#27473b;font-size:12px;font-weight:800;flex:none}
.nd-title-row h3{margin:0 0 4px;font-size:18px;color:#27473b}
.nd-title-row p{margin:0;font-size:13px;color:#27473b}
.nd-mode-switch,.nd-list-tabs{display:inline-flex;background:#f8f8f0;border:1px solid #dce5d7;border-radius:10px;padding:3px;gap:4px}
.nd-mode-switch button,.nd-list-tabs button{border:0;background:transparent;color:#27473b;padding:7px 12px;border-radius:8px;font-size:12.5px;font-weight:700;cursor:pointer}
.nd-mode-switch button.active,.nd-list-tabs button.active{background:#245c48;color:#fff}
.nd-upload-grid{display:grid;grid-template-columns:minmax(260px,1.05fr) minmax(300px,1fr);gap:18px}
.nd-dropzone{position:relative;border:1.5px dashed #7e8b7d;border-radius:14px;background:#fbfcf7;min-height:175px;padding:18px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;text-align:center;cursor:pointer}
.nd-dropzone:hover{border-color:#27473b;background:#f8f8f0}
.nd-dropzone input{position:absolute;inset:0;opacity:0;cursor:pointer}
.nd-upload-icon{width:40px;height:40px;border-radius:12px;background:#f8f8f0;color:#27473b;font-size:22px;font-weight:800;display:grid;place-items:center}
.nd-dropzone strong{font-size:15px;color:#27473b}
.nd-dropzone small{font-size:12px;color:#27473b;line-height:1.5;max-width:420px}
.nd-upload-side{display:grid;gap:12px;align-content:start}
.nd-upload-side label{display:grid;gap:6px;font-size:13px;font-weight:700;color:#27473b}
.nd-upload-side input,.nd-pair-grid input{width:100%;padding:9px 12px;border:1px solid #dce5d7;border-radius:9px;font-size:13px;color:#27473b;background:#fff;box-sizing:border-box}
.nd-col-hint{padding:10px 12px;border-radius:10px;background:#fbfcf7;border:1px solid #dce5d7;font-size:12px;color:#27473b;line-height:1.55}
.nd-col-hint b{display:block;color:#385749;margin-bottom:3px}
.nd-primary-btn{border:0;border-radius:10px;background:#245c48;color:#fff;padding:11px 18px;font-size:13.5px;font-weight:700;cursor:pointer}
.nd-primary-btn:hover:not(:disabled){background:#385749}
.nd-primary-btn:disabled{opacity:.5;cursor:not-allowed}
.nd-parse-preview{background:#fbfcf7;border:1px solid #dce5d7;border-radius:12px;padding:14px;display:grid;gap:10px}
.nd-parse-head{display:grid;gap:8px}
.nd-parse-head strong{font-size:13.5px;color:#385749}
.nd-col-badges{display:flex;flex-wrap:wrap;gap:6px}
.nd-col-badges span{padding:3px 9px;border-radius:999px;background:#fff;border:1px solid #b7cbb4;color:#27473b;font-size:11.5px;font-weight:700}
.nd-pair-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.nd-pair-grid label{display:grid;gap:6px;font-size:13px;font-weight:700;color:#27473b}
.nd-pair-grid small{font-weight:400;font-size:12px;color:#27473b}
.nd-list-controls{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.nd-search{min-width:220px;padding:8px 12px;border:1px solid #dce5d7;border-radius:9px;font-size:13px;color:#27473b;background:#fff}
.nd-loading{padding:28px;text-align:center;color:#27473b;font-size:13px}
.nd-table-wrap{width:100%;overflow-x:auto}
.nd-table{width:100%;border-collapse:collapse;font-size:12.5px;color:#27473b;min-width:860px}
.nd-table th{background:#f8f8f0;color:#000000;font-weight:800;padding:11px 10px;text-align:left;border-bottom:1px solid #dce5d7;white-space:nowrap}
.nd-table td{padding:11px 10px;border-bottom:1px solid #f8f8f0;vertical-align:top;color:#27473b}
.nd-table td strong{display:block;font-size:13px;color:#000000}
.nd-table td small{display:block;font-size:11.5px;color:#27473b;margin-top:2px}
.nd-table-compact{min-width:760px;font-size:12px;background:#fff}
.nd-table-compact th,.nd-table-compact td{padding:7px 8px}
.nd-num{white-space:nowrap;font-variant-numeric:tabular-nums;color:#000000}
.nd-ing-pills{display:flex;flex-wrap:wrap;gap:5px}
.nd-ing-pills span{padding:2px 7px;border-radius:6px;background:#f8f8f0;border:1px solid #dce5d7;color:#27473b;font-size:11.5px;font-weight:600}
.nd-cat-tag{display:inline-block;padding:2px 8px;border-radius:999px;background:#f8f8f0;color:#385749;font-size:11.5px;font-weight:700}
.nd-tail-tag{font-style:normal;margin-left:5px;padding:1px 6px;border-radius:999px;background:#fff3e0;color:#9a5200;font-size:11px;font-weight:700}
.nd-empty{text-align:center;padding:24px;color:#27473b}
@media(max-width:860px){.nd-stats{grid-template-columns:repeat(2,1fr)}.nd-upload-grid,.nd-pair-grid{grid-template-columns:1fr}}
</style>

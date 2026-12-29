<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

export interface CardSelectOption {
  value: string | number
  label: string
  badge?: string
  meta?: string
  sub?: string
  disabled?: boolean
}

const props = withDefaults(defineProps<{
  modelValue: string | number
  options: CardSelectOption[]
  placeholder?: string
  variant?: 'popover' | 'cards' | 'pills'
  columns?: number
  searchable?: boolean
  ariaLabel?: string
}>(), {
  placeholder: '请选择',
  variant: 'popover',
  columns: 2,
  searchable: false,
  ariaLabel: '选择项',
})

const emit = defineEmits<{
  (event: 'update:modelValue', value: string | number): void
  (event: 'change', value: string | number): void
}>()

const open = ref(false)
const keyword = ref('')
const rootEl = ref<HTMLElement | null>(null)
const triggerEl = ref<HTMLButtonElement | null>(null)
const panelEl = ref<HTMLElement | null>(null)
const panelStyle = ref<Record<string, string>>({})

const selectedOption = computed(() =>
  props.options.find(o => String(o.value) === String(props.modelValue)) ?? null,
)

const filteredOptions = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return props.options
  return props.options.filter(o =>
    `${o.label} ${o.badge ?? ''} ${o.meta ?? ''} ${o.sub ?? ''}`.toLowerCase().includes(kw),
  )
})

function updatePanelPosition(): void {
  const el = triggerEl.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  const vw = window.innerWidth
  const vh = window.innerHeight
  const desiredWidth = Math.min(vw - 24, Math.max(rect.width, props.columns >= 2 ? 440 : 260))
  let left = rect.left
  if (left + desiredWidth > vw - 12) {
    left = Math.max(12, vw - desiredWidth - 12)
  }
  const spaceBelow = vh - rect.bottom - 14
  const spaceAbove = rect.top - 14
  const estHeight = Math.min(340, Math.max(150, Math.ceil(props.options.length / Math.max(1, props.columns)) * 78 + 56))
  const openUp = spaceBelow < Math.min(220, estHeight) && spaceAbove > spaceBelow
  const maxHeight = Math.max(160, Math.min(340, openUp ? spaceAbove - 8 : spaceBelow - 8))
  panelStyle.value = openUp
    ? {
        position: 'fixed',
        left: `${Math.round(left)}px`,
        bottom: `${Math.round(vh - rect.top + 6)}px`,
        width: `${Math.round(desiredWidth)}px`,
        maxHeight: `${Math.round(maxHeight)}px`,
      }
    : {
        position: 'fixed',
        left: `${Math.round(left)}px`,
        top: `${Math.round(rect.bottom + 6)}px`,
        width: `${Math.round(desiredWidth)}px`,
        maxHeight: `${Math.round(maxHeight)}px`,
      }
}

function toggleOpen(): void {
  open.value = !open.value
  if (open.value) {
    void nextTick(updatePanelPosition)
  }
}

function pick(opt: CardSelectOption): void {
  if (opt.disabled) return
  emit('update:modelValue', opt.value)
  emit('change', opt.value)
  open.value = false
  keyword.value = ''
}

function onDocClick(e: MouseEvent): void {
  if (!open.value) return
  const target = e.target as Node
  if (rootEl.value?.contains(target) || panelEl.value?.contains(target)) return
  open.value = false
}

function onViewportChange(e?: Event): void {
  if (!open.value) return
  if (e?.type === 'scroll' && panelEl.value && e.target instanceof Node && panelEl.value.contains(e.target)) {
    return
  }
  updatePanelPosition()
}

function onKeyDown(e: KeyboardEvent): void {
  if (e.key === 'Escape' && open.value) open.value = false
}

onMounted(() => {
  document.addEventListener('mousedown', onDocClick)
  document.addEventListener('keydown', onKeyDown)
  window.addEventListener('resize', onViewportChange)
  window.addEventListener('scroll', onViewportChange, true)
})

onBeforeUnmount(() => {
  document.removeEventListener('mousedown', onDocClick)
  document.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('resize', onViewportChange)
  window.removeEventListener('scroll', onViewportChange, true)
})
</script>

<template>
  <!-- 模式 1：直接平铺卡片选择器（对标已接入数据集卡片风格） -->
  <div
    v-if="variant === 'cards'"
    class="cs-card-grid"
    :style="{ '--cs-cols': String(columns) }"
    role="radiogroup"
    :aria-label="ariaLabel"
  >
    <button
      v-for="opt in options"
      :key="String(opt.value)"
      type="button"
      class="cs-card-opt"
      :class="{ active: String(opt.value) === String(modelValue), disabled: opt.disabled }"
      :disabled="opt.disabled"
      :aria-checked="String(opt.value) === String(modelValue)"
      role="radio"
      @click="pick(opt)"
    >
      <span class="cs-card-top">
        <strong>{{ opt.label }}</strong>
        <em v-if="opt.badge">{{ opt.badge }}</em>
      </span>
      <span v-if="opt.meta" class="cs-card-meta">{{ opt.meta }}</span>
      <small v-if="opt.sub">{{ opt.sub }}</small>
    </button>
  </div>

  <!-- 模式 2：紧凑胶囊卡片组（适合 2–4 个短选项，如 1 跳 / 2 跳、可用 / 停用） -->
  <div v-else-if="variant === 'pills'" class="cs-pill-group" role="radiogroup" :aria-label="ariaLabel">
    <button
      v-for="opt in options"
      :key="String(opt.value)"
      type="button"
      class="cs-pill-opt"
      :class="{ active: String(opt.value) === String(modelValue), disabled: opt.disabled }"
      :disabled="opt.disabled"
      role="radio"
      :aria-checked="String(opt.value) === String(modelValue)"
      @click="pick(opt)"
    >
      <span>{{ opt.label }}</span>
      <em v-if="opt.badge">{{ opt.badge }}</em>
    </button>
  </div>

  <!-- 模式 3：点击展开的卡片式选择面板（替代原生 <select>，Teleport 防裁切） -->
  <div ref="rootEl" v-else class="cs-popover-wrap" :class="{ open }">
    <button
      ref="triggerEl"
      type="button"
      class="cs-trigger"
      :aria-expanded="open"
      :aria-label="ariaLabel"
      @click="toggleOpen"
    >
      <span class="cs-trigger-main">
        <strong>{{ selectedOption?.label ?? placeholder }}</strong>
        <em v-if="selectedOption?.badge" class="cs-trigger-badge">{{ selectedOption.badge }}</em>
      </span>
      <svg class="cs-chevron" viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
        <path d="M5.5 7.5L10 12l4.5-4.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </button>

    <Teleport to="body">
      <div
        v-if="open"
        ref="panelEl"
        class="cs-panel"
        :style="panelStyle"
        role="listbox"
        :aria-label="ariaLabel"
      >
        <input
          v-if="searchable || options.length > 7"
          v-model="keyword"
          class="cs-search"
          placeholder="输入关键词快速筛选…"
          @click.stop
        >
        <div class="cs-panel-grid" :class="{ single: columns === 1 }">
          <button
            v-for="opt in filteredOptions"
            :key="String(opt.value)"
            type="button"
            class="cs-card-opt cs-panel-card"
            :class="{ active: String(opt.value) === String(modelValue), disabled: opt.disabled }"
            :disabled="opt.disabled"
            role="option"
            :aria-selected="String(opt.value) === String(modelValue)"
            @click="pick(opt)"
          >
            <span class="cs-card-top">
              <strong>{{ opt.label }}</strong>
              <em v-if="opt.badge">{{ opt.badge }}</em>
            </span>
            <span v-if="opt.meta" class="cs-card-meta">{{ opt.meta }}</span>
            <small v-if="opt.sub">{{ opt.sub }}</small>
          </button>
          <p v-if="!filteredOptions.length" class="cs-empty">没有匹配的选择项</p>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.cs-card-grid{display:grid;grid-template-columns:repeat(var(--cs-cols,2),minmax(0,1fr));gap:10px}
.cs-card-opt{display:grid;gap:4px;text-align:left;padding:11px 13px;border-radius:12px;border:1.5px solid #dce5d7;background:#ffffff;cursor:pointer;transition:all .14s;align-content:start}
.cs-card-opt:hover:not(:disabled){border-color:#7e8b7d;background:#fbfcf7}
.cs-card-opt.active{border-color:#27473b;background:#f8f8f0;box-shadow:0 4px 12px #27473b16}
.cs-card-opt.disabled{opacity:.48;cursor:not-allowed}
.cs-card-top{display:flex;justify-content:space-between;align-items:center;gap:8px}
.cs-card-top strong{font-size:13.5px;color:#000000;font-weight:700;word-break:break-word}
.cs-card-top em{font-style:normal;padding:2px 8px;border-radius:999px;background:#f8f8f0;color:#385749;font-size:11px;font-weight:700;white-space:nowrap;flex:none}
.cs-card-opt.active .cs-card-top em{background:#245c48;color:#ffffff}
.cs-card-meta{font-size:12px;color:#27473b;font-weight:700}
.cs-card-opt small{font-size:11.5px;color:#27473b;line-height:1.45}

.cs-pill-group{display:flex;flex-wrap:wrap;gap:8px}
.cs-pill-opt{display:inline-flex;align-items:center;gap:6px;padding:8px 13px;border-radius:10px;border:1.5px solid #dce5d7;background:#fff;color:#27473b;font-size:12.5px;font-weight:700;cursor:pointer;transition:all .14s}
.cs-pill-opt:hover:not(:disabled){border-color:#7e8b7d;background:#fbfcf7}
.cs-pill-opt.active{border-color:#27473b;background:#f8f8f0;color:#385749;box-shadow:0 3px 10px #27473b14}
.cs-pill-opt em{font-style:normal;padding:1px 7px;border-radius:999px;background:#f8f8f0;color:#385749;font-size:11px}
.cs-pill-opt.active em{background:#245c48;color:#fff}

.cs-popover-wrap{position:relative;width:100%}
.cs-trigger{width:100%;display:flex;justify-content:space-between;align-items:center;gap:10px;padding:8px 12px;border-radius:10px;border:1.5px solid #dce5d7;background:#fff;color:#27473b;font-size:13px;cursor:pointer;text-align:left;transition:all .14s;min-height:40px;box-sizing:border-box}
.cs-trigger:hover{border-color:#7e8b7d;background:#fbfcf7}
.cs-popover-wrap.open .cs-trigger{border-color:#27473b;background:#fbfcf7;box-shadow:0 0 0 3px #27473b18}
.cs-trigger-main{display:flex;align-items:center;gap:8px;min-width:0;flex:1}
.cs-trigger-main strong{font-size:13px;font-weight:700;color:#000000;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.cs-trigger-badge{font-style:normal;padding:1px 7px;border-radius:999px;background:#f8f8f0;color:#385749;font-size:11px;font-weight:700;white-space:nowrap;flex:none}
.cs-chevron{color:#27473b;flex:none;transition:transform .16s}
.cs-popover-wrap.open .cs-chevron{transform:rotate(180deg)}
@media(max-width:720px){.cs-card-grid{grid-template-columns:1fr}}
</style>

<style>
.cs-panel{z-index:3200;background:#fff;border:1.5px solid #b7cbb4;border-radius:14px;box-shadow:0 18px 42px rgba(40, 34, 28,.20);padding:10px;display:grid;gap:8px;overflow-y:auto;overflow-x:hidden;box-sizing:border-box}
.cs-panel .cs-search{width:100%;padding:8px 10px;border:1px solid #dce5d7;border-radius:8px;font-size:12.5px;color:#27473b;background:#fbfcf7;outline:none;box-sizing:border-box}
.cs-panel .cs-search:focus{border-color:#27473b;background:#fff}
.cs-panel .cs-panel-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.cs-panel .cs-panel-grid.single{grid-template-columns:1fr}
.cs-panel .cs-card-opt{display:grid;gap:4px;text-align:left;padding:10px 12px;border-radius:12px;border:1.5px solid #dce5d7;background:#ffffff;cursor:pointer;transition:all .14s;align-content:start;min-width:0}
.cs-panel .cs-card-opt:hover:not(:disabled){border-color:#7e8b7d;background:#fbfcf7}
.cs-panel .cs-card-opt.active{border-color:#27473b;background:#f8f8f0;box-shadow:0 4px 12px rgba(40, 34, 28,.12)}
.cs-panel .cs-card-opt.disabled{opacity:.48;cursor:not-allowed}
.cs-panel .cs-card-top{display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:6px}
.cs-panel .cs-card-top strong{font-size:13px;color:#000000;font-weight:700;overflow-wrap:anywhere;min-width:0}
.cs-panel .cs-card-top em{font-style:normal;padding:2px 8px;border-radius:999px;background:#f8f8f0;color:#385749;font-size:11px;font-weight:700;white-space:nowrap;flex:none}
.cs-panel .cs-card-opt.active .cs-card-top em{background:#245c48;color:#ffffff}
.cs-panel .cs-card-meta{font-size:11.5px;color:#27473b;font-weight:700}
.cs-panel .cs-card-opt small{font-size:11.5px;color:#27473b;line-height:1.4}
.cs-panel .cs-empty{grid-column:1/-1;margin:8px 0;text-align:center;font-size:12px;color:#27473b}
@media(max-width:720px){.cs-panel .cs-panel-grid{grid-template-columns:1fr}}
</style>

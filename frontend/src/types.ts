export type NutrientKey = 'energy_kcal' | 'protein_g' | 'fat_g' | 'carbs_g' | 'fiber_g' | 'sodium_mg'
export type Nutrients = Record<NutrientKey, number>
export interface NutritionDatasetOption { id: 'current' | 'demo'; name: string; is_demo: boolean }
export interface Summary { ingredient_count: number; recipe_count: number; tail_count: number; tail_threshold: number; edge_count: number; nutrients: Record<NutrientKey, string>; dataset_title: string; is_demo: boolean }
export interface IngredientRow { id: string; name: string; category: string; frequency: number; tail: boolean; per_100g: Nutrients }
export interface Ingredient { id: string; name: string; category?: string; per_100g: Nutrients }
export interface SimilarIngredient { id: string; name: string; score: number; frequency: number }
export interface Neighbor { id: string; name: string; score: number; source: 'observed' | 'inferred' }
export interface IngredientDetail { ingredient: Ingredient; frequency: number; tail: boolean; similar: SimilarIngredient[]; neighbors: Neighbor[] }
export interface RecipePart { name: string; grams: number }
export interface InferredLink { requested: string; matched: string; score: number }
export interface Recommendation { id: string; name: string; score: number; nutrition_score: number; preference_score: number; nutrition: Nutrients; ingredients: RecipePart[]; servings: number; tail_ingredients: string[]; inferred_links: InferredLink[]; deviation: number | null }
export interface RecipeSummary { id: string; name: string; nutrition: Nutrients }
export interface NutritionTableRecipe {
  id: string; name: string; servings: number; total_grams: number
  ingredients: { id: string; name: string; category: string; grams: number }[]
  nutrition: Nutrients
}
export interface NutritionTableIngredient {
  id: string; name: string; category: string; frequency: number; tail: boolean; per_100g: Nutrients
}
export interface NutritionTableResponse {
  summary: Summary; recipes: NutritionTableRecipe[]; ingredients: NutritionTableIngredient[]
}
export interface NutrientConstraint { op: 'range' | 'lte' | 'gte' | 'eq'; min?: number; max?: number; target: number; label: string }
export interface TgoIqdPhase1 {
  init_energy: number; target_energy: number | null; scale_factor: number
  before_grams: Record<string, number>; after_grams: Record<string, number>
  nutrition_before: Nutrients; nutrition_after: Nutrients
  max_dev_before: number; max_dev_after: number; mare_before: number; mare_after: number
}
export interface TgoIqdStep {
  iter: number; alpha: number; nutrient_key: NutrientKey; nutrient_label: string; prev_dev_pct: number
  ingredient_id: string; ingredient_name: string; nutri_tag: string
  old_grams: number; delta_grams: number; new_grams: number; max_dev_pct: number; mare_pct: number
}
export interface TgoIqdConvergencePoint { iter: number; stage: string; max_dev: number; mare: number }
export interface GeneratedRecipe {
  source_id: string; source_name: string; servings: number
  ingredients: (RecipePart & { id: string; init_grams?: number; phase1_grams?: number; tags?: string[] })[]
  nutrition: Nutrients; targets: Partial<Nutrients>; constraints?: Partial<Record<NutrientKey, NutrientConstraint>>
  deviations: Partial<Nutrients>; max_deviation: number; mare?: number; passed: boolean; tolerance: number
  iterations: number; method: string
  phase1?: TgoIqdPhase1; phase2_steps?: TgoIqdStep[]; total_phase2_steps?: number; convergence?: TgoIqdConvergencePoint[]
}
export interface ImportData { ingredients: Ingredient[]; recipes: { id: string; name: string; servings: number; ingredients: { id: string; grams: number }[] }[] }
export interface User { id: number; username: string }
export interface ConversationSummary { id: number; title: string; updated_at: number }
export interface ChatMessage { id: number; role: 'user' | 'assistant'; content: string; mode: string; created_at: number }
export interface Conversation extends ConversationSummary { messages: ChatMessage[]; references?: { name: string; score: number; per_serving: Nutrients }[] }
export interface ModelOption { id: string; label: string; provider: string; model_type?: string; available: boolean; configured?: boolean; message: string }
export interface ModelCatalog { default: string; models: ModelOption[] }
export interface ModelCenterItem {
  id: number; name: string; model_type: 'api' | 'local'; description: string
  base_url: string; provider: string; status: 'available' | 'disabled'
  is_nutrition_llm: boolean; base_backbone: string; nutrition_tasks: string; source_ref: string
  has_api_key: boolean; api_key_masked: string; created_at: string; updated_at: string
}
export interface ModelCenterResponse {
  nutrition_models: ModelCenterItem[]
  api_models: ModelCenterItem[]; local_models: ModelCenterItem[]; items: ModelCenterItem[]
  summary: { total: number; api_count: number; local_count: number; nutrition_domain_count: number; available_count: number }
}
export interface KgValidationCheck { name: string; passed: boolean; detail: string }
export interface KgValidationResult {
  valid: boolean; format: string; total_rows: number; valid_rows: number; error_rows: number
  checks: KgValidationCheck[]; errors: string[]
  llm_scored?: boolean; model_used?: string; scoring_note?: string
  preview: { head: string; relation: string; tail: string; confidence: number; confidence_by_llm?: boolean; head_type: string; tail_type: string; source: string; evidence: string }[]
}
export interface SubgraphNode { id: string; label: string; type: string; attrs: Record<string, string | number> }
export interface SubgraphEdge { id: string; source: string; target: string; relation: string; kind: 'observed' | 'target' | 'attribute' | 'inferred' | 'kg' }
export interface TaskBResult {
  sparql_query: string; root_ingredient: string; ingredient_ids: string[]; ingredient_names: string[]
  ingredient_subgraph: { focus: string | null; nodes: SubgraphNode[]; edges: SubgraphEdge[] }
  generated_name: string; tgo_iqd: GeneratedRecipe
}
export interface RecipeQaPredictResult {
  question: string
  task_mode?: 'task_a' | 'task_b'
  sparql_query?: string
  parsed: {
    health_status?: string
    targets: Partial<Nutrients>; constraints?: Partial<Record<NutrientKey, NutrientConstraint>>
    likes: string[]; likes_names: string[]
    dislikes: string[]; dislikes_names: string[]
    semantic_elements: { what: string; health_status?: string; how: string; preferences: string[]; exclusions: string[]; unknown_mentions: string[] }
  }
  kg_hit: boolean; miss_reasons: string[]; answer_summary: string
  matched_recipes: Recommendation[]; closest_recipe: Recommendation | null; fallback_candidates: Recommendation[]
  subgraph: { focus: string | null; nodes: SubgraphNode[]; edges: SubgraphEdge[] }
  subgraphs?: Record<string, { focus: string | null; nodes: SubgraphNode[]; edges: SubgraphEdge[] }>
  task_b?: TaskBResult | null
  kg_evidence: KgTriple[]
}
export interface RecipeRagGenerateResult {
  refined: GeneratedRecipe
  rag_context: {
    user_question: string; nutrition_targets: Partial<Nutrients>; likes: string[]; dislikes: string[]
    base_recipe: string; refined_ingredients: (RecipePart & { id: string })[]; verified_nutrition: Nutrients
    target_passed: boolean; kg_triples: string[]
  }
  generated_text: string; model_used: string; llm_status: string
}
export interface SourceCatalog { source: string | null; source_file?: string; sha256?: string; foundation_count?: number; complete_count?: number; selection?: string; records: { fdc_id: string; name: string; publication_date: string; per_100g: Nutrients; energy_nutrient_id: string }[] }
export interface FoodcomIngredient { id: number; name: string; frequency: number }
export interface FoodcomRecipe { id: number; name: string; minutes?: number; ingredient_count?: number }
export interface FoodcomSummary { available: boolean; source?: string; source_file?: string; recipe_count?: number; ingredient_count?: number; tail_count?: number; link_count?: number; tail_threshold?: number; skipped_rows?: number; note?: string; top_ingredients?: FoodcomIngredient[]; tail_examples?: FoodcomIngredient[] }
export interface FoodcomGraphStatistics {
  available: boolean; node_count: number; edge_count: number; entity_type_count: number; relation_type_count: number
  node_types: KgCount[]; relation_types: KgCount[]; frequency_bins: { label: string; count: number }[]
}
export interface FoodcomGraphTriple {
  recipe_id: number; recipe_name: string; ingredient_id: number; ingredient_name: string; ingredient_frequency: number
}
export interface FoodcomGraphTriplePage {
  items: FoodcomGraphTriple[]; total: number; page: number; page_size: number
}
export interface FoodcomSearch { ingredients: FoodcomIngredient[]; recipes: FoodcomRecipe[] }
export interface FoodcomDetail extends FoodcomIngredient { tail: boolean; neighbors: (FoodcomIngredient & { cooccur: number })[]; recipes: FoodcomRecipe[] }

export interface KgDataset { id: number; name: string; filename: string; source: string; imported_at: string; triple_count: number }
export interface KgCount { name: string; count: number }
export interface KgSummary {
  available: boolean; datasets: KgDataset[]; dataset: KgDataset | null
  node_count?: number; edge_count?: number; entity_type_count?: number; relation_type_count?: number
  node_types?: KgCount[]; relation_types?: KgCount[]; confidence_bins?: { label: string; count: number }[]
  average_confidence?: number; min_confidence?: number; max_confidence?: number
  top_entities?: { name: string; type: string; degree: number }[]
}
export interface KgTriple {
  id: number; dataset_id: number; head: string; relation: string; tail: string; confidence: number | null
  head_id?: string; tail_id?: string
  evidence: string; source: string; head_type: string; tail_type: string
}
export interface KgTriplePage { items: KgTriple[]; total: number; page: number; page_size: number }

export interface KgGraphNode { id: string; label: string; type: string; degree: number }
export interface KgExplore {
  dataset: KgDataset | null; focus: KgGraphNode | null
  nodes: KgGraphNode[]; edges: KgTriple[]; depth: number
}

export interface PredictionEntity { name: string; type: string; degree: number }
export interface UkgModelOption { id: string; name: string; paper: string; desc: string }
export interface PredictionTestSample {
  id: number; head: string; head_type: string; relation: string; masked_tail: string
  ground_truth: string; tail_type: string; confidence: number; query_text: string
}
export interface PredictionTestSetResponse {
  dataset_id: number | null; models: UkgModelOption[]; samples: PredictionTestSample[]
}
export interface PredictionTaskSummary {
  id: number; dataset_id: number; dataset_name: string; name: string; target_name: string; target_type: string
  relation: string; method: string; model_name?: string; status?: 'pending' | 'completed'; progress?: number
  created_at: string; candidate_count: number
}
export interface PredictionReference {
  reference_id: number; similar_entity: string
  shared_neighbors: { relation: string; entity: string; entity_type: string }[]
  similarity: number; observed_confidence: number; source: string; evidence: string
}
export interface PredictionCandidate {
  rank: number; tail: string; tail_type: string; score: number
  support_count: number; status: string; references: PredictionReference[]
}
export interface PredictionTask {
  id: number; name: string; created_at: string; dataset: KgDataset
  target_name: string; target_type: string; relation: string; method: string
  model_name?: string; status?: 'pending' | 'completed'; progress?: number
  note: string; existing_count: number; candidates: PredictionCandidate[]
}
export interface RecipeQaSavedTask {
  id: number; question: string; task_mode: 'task_a' | 'task_b'; status: string
  recipe_name: string; summary_text: string; created_at: string
  answer: {
    recipe?: string
    top_recipes?: { name: string; score: number; ingredients: { name: string; amount_g: number }[]; nutrition: Nutrients }[]
    ingredients?: { name: string; amount_g: number }[]
    nutrition?: Nutrients
    constraints?: Record<string, string>
  }
}

export interface DiyCheck { key: NutrientKey; actual: number; target: number; deviation: number; passed: boolean }
export interface DiyEvidenceRecipe { id: number | string; name: string; ingredient_count: number; overlap: number; similarity: number }
export interface DiyPairEvidence {
  first: string; second: string; count: number; mapped: boolean
  examples: { id: number | string; name: string }[]
}
export interface DiyEvidence {
  available: boolean; source?: string
  mapped: { local_id: string; local_name: string; foodcom_id: number | string; foodcom_name: string; frequency: number }[]
  unmapped: string[]; related_recipes: DiyEvidenceRecipe[]
  pairs: DiyPairEvidence[]; pair_total: number; pair_supported: number
  pair_strength?: number; support_score: number | null; note: string
}
export interface DiyRequiredCheck {
  required_ids: string[]; required_names: string[]; matched_names: string[]; missing_names: string[]
  all_present: boolean; structure_tags: string[]; structure_complete: boolean; score: number; summary: string
}
export interface DiyCompatibilityPair {
  first: string; second: string; status: 'compatible' | 'conflict' | 'caution' | 'neutral'
  label: string; reason: string; tip: string; evidence_count: number
}
export interface DiyCompatibility {
  pairs: DiyCompatibilityPair[]; compatible_count: number; conflict_count: number
  caution_count: number; neutral_count: number
}
export interface DiyNutrientDiff {
  key: NutrientKey; custom_val: number; standard_val: number; target_val: number
  delta: number; pct_diff: number; custom_passed: boolean; standard_passed: boolean
}
export interface DiySimilarRecipe {
  id: number | string; name: string; servings: number; ingredient_count: number; overlap: number
  similarity: number; ingredient_similarity: number; kg_similarity: number; nutrition_similarity: number
  shared_ingredients: string[]; match_reasons: string[]
  standard_ingredients: { id: string; name: string; category: string; grams: number; share_pct: number; is_shared: boolean }[]
  standard_nutrition: Nutrients
  standard_macro_ratio: { protein_pct: number; fat_pct: number; carbs_pct: number }
  standard_support_score: number; standard_nutrition_score: number; standard_passed_count: number
  comparison: {
    custom_only_ingredients: string[]; standard_only_ingredients: string[]
    nutrient_diffs: DiyNutrientDiff[]; suggestions: string[]
  }
}
export interface DiyAssessment {
  recipe_name: string
  dataset_title: string; is_demo_nutrition: boolean
  mapping_meta: { ingredient_count: number; unit_grams: number; source: string }
  parts: { id: string; name: string; category?: string; grams: number; per_serving_grams?: number; share_pct?: number; required?: boolean }[]
  servings: number
  nutrition: Nutrients
  macro_ratio: { protein_pct: number; fat_pct: number; carbs_pct: number }
  nutrition_score: number; checks: DiyCheck[]
  nutrition_passed: boolean
  required_check: DiyRequiredCheck
  compatibility: DiyCompatibility
  similar_recipes: DiySimilarRecipe[]
  evidence: DiyEvidence
}


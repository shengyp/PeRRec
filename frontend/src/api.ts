import type { Conversation, ConversationSummary, DiyAssessment, FoodcomDetail, FoodcomGraphStatistics, FoodcomGraphTriplePage, FoodcomSearch, FoodcomSummary, GeneratedRecipe, IngredientDetail, IngredientRow, ImportData, KgExplore, KgSummary, KgTriple, KgTriplePage, KgValidationResult, ModelCatalog, ModelCenterItem, ModelCenterResponse, NutritionDatasetOption, NutritionTableResponse, NutrientKey, PredictionEntity, PredictionTask, PredictionTaskSummary, PredictionTestSetResponse, RecipeQaPredictResult, RecipeQaSavedTask, RecipeRagGenerateResult, RecipeSummary, Recommendation, SourceCatalog, Summary, User } from './types'

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, body === undefined ? undefined : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const result: unknown = await response.json()
  if (!response.ok) throw new Error(typeof result === 'object' && result !== null && 'error' in result ? String(result.error) : '请求失败')
  return result as T
}

export const api = {
  me: () => request<User>('/api/me'),
  login: (username: string, password: string) => request<User>('/api/login', { username, password }),
  register: (username: string, password: string) => request<User>('/api/register', { username, password }),
  logout: () => request<{ ok: boolean }>('/api/logout', {}),
  conversations: () => request<ConversationSummary[]>('/api/conversations'),
  conversation: (id: number) => request<Conversation>(`/api/conversations/${id}`),
  chat: (question: string, conversation_id: number | null, model_id: string, nutrition_dataset = 'current') => request<Conversation>('/api/chat', { question, conversation_id, model_id, nutrition_dataset }),
  models: () => request<ModelCatalog>('/api/models'),
  modelCenter: () => request<ModelCenterResponse>('/api/model-center'),
  createModel: (payload: { name: string; model_type: 'api' | 'local'; description: string; api_key?: string; base_url?: string; provider?: string; status: 'available' | 'disabled'; is_nutrition_llm?: boolean; base_backbone?: string; nutrition_tasks?: string; source_ref?: string }) => request<ModelCenterItem>('/api/model-center/create', payload),
  updateModel: (payload: { id: number; name: string; model_type: 'api' | 'local'; description: string; api_key?: string; keep_existing_key?: boolean; base_url?: string; provider?: string; status: 'available' | 'disabled'; is_nutrition_llm?: boolean; base_backbone?: string; nutrition_tasks?: string; source_ref?: string }) => request<ModelCenterItem>('/api/model-center/update', payload),
  deleteModel: (id: number) => request<ModelCenterResponse>('/api/model-center/delete', { id }),
  recipeQaPredict: (question: string, nutrition_dataset = 'current', overrides?: { targets?: Partial<Record<NutrientKey, number>>; likes?: string[]; dislikes?: string[] }) => request<RecipeQaPredictResult>('/api/recipe-qa/predict', { question, nutrition_dataset, overrides }),
  recipeQaRagGenerate: (payload: { question: string; nutrition_dataset?: string; recipe_id: string; targets: Partial<Record<NutrientKey, number>>; likes?: string[]; dislikes?: string[]; model_id?: string; custom_grams?: Record<string, number>; ingredient_ids?: string[]; constraints?: Record<string, unknown> }) => request<RecipeRagGenerateResult>('/api/recipe-qa/rag-generate', payload),
  nutritionDatasets: () => request<NutritionDatasetOption[]>('/api/nutrition-datasets'),
  summary: (nutrition_dataset = 'current') => request<Summary>('/api/summary?nutrition_dataset=' + nutrition_dataset),
  ingredients: (nutrition_dataset = 'current') => request<IngredientRow[]>('/api/ingredients?nutrition_dataset=' + nutrition_dataset),
  sourceCatalog: () => request<SourceCatalog>('/api/source-catalog'),
  foodcomSummary: () => request<FoodcomSummary>('/api/foodcom/summary'),
  foodcomGraphStatistics: () => request<FoodcomGraphStatistics>('/api/foodcom/graph-statistics'),
  foodcomGraphExplore: (q: string, nodeType: string, depth: number) => request<KgExplore>('/api/foodcom/graph-explore?q=' + encodeURIComponent(q) + '&node_type=' + encodeURIComponent(nodeType) + '&depth=' + depth),
  foodcomGraphTriples: (q: string, page: number) => request<FoodcomGraphTriplePage>('/api/foodcom/graph-triples?q=' + encodeURIComponent(q) + '&page=' + page),
  foodcomSearch: (query: string) => request<FoodcomSearch>(`/api/foodcom/search?q=${encodeURIComponent(query)}`),
  foodcomIngredient: (id: number) => request<FoodcomDetail>(`/api/foodcom/ingredient/${id}`),
  ingredient: (id: string, nutrition_dataset = 'current') => request<IngredientDetail>(`/api/ingredient/${encodeURIComponent(id)}?nutrition_dataset=${nutrition_dataset}`),
  recommend: (targets: Partial<Record<NutrientKey, number>>, likes: string[], dislikes: string[], nutrition_dataset = 'current') => request<Recommendation[]>('/api/recommend', { targets, likes, dislikes, nutrition_dataset }),
  recipes: (nutrition_dataset = 'current') => request<RecipeSummary[]>('/api/recipes?nutrition_dataset=' + nutrition_dataset),
  nutritionTable: (nutrition_dataset = 'current') => request<NutritionTableResponse>('/api/nutrition-table?nutrition_dataset=' + nutrition_dataset),
  generate: (recipe_id: string, targets: Partial<Record<NutrientKey, number>>, nutrition_dataset = 'current') => request<GeneratedRecipe>('/api/generate', { recipe_id, targets, nutrition_dataset }),
  importCsv: (ingredient_csv: string, recipe_csv: string, source: string) => request<Summary>('/api/import-csv', { ingredient_csv, recipe_csv, source }),
  importRecipeTableCsv: (recipe_table_csv: string, source: string) => request<Summary>('/api/import-csv', { recipe_table_csv, source }),
  importIngredientMappingCsv: (ingredient_mapping_csv: string, source: string) => request<Summary>('/api/import-csv', { ingredient_mapping_csv, source }),
  importData: (data: ImportData) => request<Summary>('/api/import', data),
  kgSummary: (datasetId?: number) => request<KgSummary>('/api/kg/summary' + (datasetId ? '?dataset_id=' + datasetId : '')),
  kgTriples: (datasetId: number, q: string, page: number, relation = '', minConfidence?: number) => request<KgTriplePage>(
    '/api/kg/triples?dataset_id=' + datasetId + '&q=' + encodeURIComponent(q) + '&page=' + page
    + (relation ? '&relation=' + encodeURIComponent(relation) : '')
    + (minConfidence != null ? '&min_confidence=' + minConfidence : '')
  ),
  kgValidate: (filename: string, content: string, use_llm_confidence = false, model_id = '') => request<KgValidationResult>('/api/kg/validate', { filename, content, use_llm_confidence, model_id }),
  kgCreateTriple: (payload: { dataset_id: number; head: string; relation: string; tail: string; confidence: number; head_type: string; tail_type: string; source: string; evidence: string }) => request<KgTriple>('/api/kg/triples/create', payload),
  kgUpdateTriple: (payload: { id: number; head: string; relation: string; tail: string; confidence: number; head_type: string; tail_type: string; source: string; evidence: string }) => request<KgTriple>('/api/kg/triples/update', payload),
  kgDeleteTriple: (id: number) => request<KgSummary>('/api/kg/triples/delete', { id }),
  kgBatchDeleteTriples: (ids: number[]) => request<KgSummary>('/api/kg/triples/batch-delete', { ids }),
  kgExplore: (datasetId: number, q: string, nodeType: string, relation: string, depth: number) => request<KgExplore>('/api/kg/explore?dataset_id=' + datasetId + '&q=' + encodeURIComponent(q) + '&node_type=' + encodeURIComponent(nodeType) + '&relation=' + encodeURIComponent(relation) + '&depth=' + depth),
  predictionEntities: (datasetId: number, q: string, relation: string) => request<PredictionEntity[]>('/api/kg/entities?dataset_id=' + datasetId + '&q=' + encodeURIComponent(q) + '&relation=' + encodeURIComponent(relation)),
  predictionTestSet: (datasetId?: number) => request<PredictionTestSetResponse>('/api/kg/prediction-testset' + (datasetId ? '?dataset_id=' + datasetId : '')),
  predictionTasks: () => request<PredictionTaskSummary[]>('/api/kg/prediction-tasks'),
  predictionTask: (id: number) => request<PredictionTask>('/api/kg/prediction-tasks/' + id),
  createPredictionTask: (name: string, dataset_id: number, target_name: string, target_type: string, relation: string, max_candidates: number, model_name = 'UKGE', auto_run = false) =>
    request<PredictionTask>('/api/kg/prediction-tasks', { name, dataset_id, target_name, target_type, relation, max_candidates, model_name, auto_run }),
  runPredictionTask: (id: number) => request<PredictionTask>('/api/kg/prediction-tasks/run', { id }),
  deletePredictionTask: (id: number) => request<PredictionTaskSummary[]>('/api/kg/prediction-tasks/delete', { id }),
  recipeQaTasks: () => request<RecipeQaSavedTask[]>('/api/recipe-qa/tasks'),
  saveRecipeQaTask: (payload: { question: string; task_mode: 'task_a' | 'task_b'; recipe_name: string; summary_text: string; answer: Record<string, unknown> }) =>
    request<RecipeQaSavedTask>('/api/recipe-qa/tasks', payload),
  deleteRecipeQaTasks: (ids: number[]) => request<RecipeQaSavedTask[]>('/api/recipe-qa/tasks/delete', { ids }),
  kgImport: (filename: string, content: string, dataset_name: string, source: string, use_llm_confidence = false, model_id = '') => request<KgSummary>('/api/kg/import', { filename, content, dataset_name, source, use_llm_confidence, model_id }),
  kgRename: (dataset_id: number, name: string) => request<KgSummary>('/api/kg/datasets/rename', { dataset_id, name }),
  kgDelete: (dataset_id: number) => request<KgSummary>('/api/kg/datasets/delete', { dataset_id }),
  diyAssess: (
    parts: { id: string; grams: number }[],
    servings: number,
    targets: Record<NutrientKey, number>,
    nutrition_dataset = 'current',
    required_ids?: string[],
    recipe_name?: string,
  ) => request<DiyAssessment>('/api/diy/assess', { parts, servings, targets, nutrition_dataset, required_ids, recipe_name }),
  reset: () => request<Summary>('/api/reset', {}),
}

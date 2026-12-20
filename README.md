# 基于营养知识图谱与大语言模型的个性化食谱推荐系统

前端用 Vue 3、Vite、TypeScript 和 Vuetify 搭建，后端用 Python 标准库 HTTP 服务加 SQLite。系统把营养知识图谱（含长尾食材关联补全）、六项营养核算和本地/云端大语言模型放到同一个工作台里，支持食谱知识管理、个性化推荐、克重定制评分以及多轮营养问答。

## 模块说明

系统登录后顶部有五个功能页：

- 大模型中心：管理云端 API 模型（7 个）和本地部署模型（18 个），内置了 `FoodyLLM-8B`、`FoodSEM-LLM`、`KERL-Nutri`、`Food-R1`、`food-Qwen2-VL-2B`、`FoodLMM`、`NutriGen-Llama3-8B`、`FoodSky` 等 8 个营养与食品领域模型条目。可以在页面里搜索、新增、修改和删除配置，启用中的模型会自动出现在食谱定制和问答页面的下拉列表里。
- 营养食谱知识管理：包含“用户营养知识管理”“营养数据管理”和“知识图谱可视化”三个子页。可以上传 CSV 或 JSON 格式的四元组文件，上传前会自动检查字段和置信度范围，入库后支持单条增删改、条件筛选和统计图查看；营养数据页可以导入食材每 100 g 营养表和食谱组成表，并检索 USDA 食材来源目录；可视化页支持力导向和环形两种布局看 1～2 跳关联以及原文来源。
- 个性化营养食谱推荐：包含“个性化食谱推荐”和“食材搭配预测”两个子页。推荐页可以直接选用常见人群模板或自己填六项营养目标、偏好食材和忌口食材，也可以用一句话自动解析填入；结果区会列出参与排序的知识图谱补全线索、Top-5 候选食谱、六项营养对比表和食谱营养关系图。如果条件太严找不到现成食谱，页面会说明差在哪一项，并给出跳到食谱定制页继续调整的入口。食材搭配预测页支持按单个食材查潜在新搭配，选好后可以直接带回推荐页使用。
- 个性化营养食谱定制：包含“智能克重与AI定制”“自拟配方评分评估”和“食谱效果对比”三个子页。克重定制页可以选基础食谱和大模型，按目标自动调克重或拖滑块微调，算完六项营养后由大模型生成食谱方案；自拟配方页可以自己搭食材和克数，结合食谱库与知识图谱算出搭配支持分和营养达标分。
- 个性化营养食谱问答：左栏历史对话、中间聊天区、右栏候选食谱依据。提问前可以切换大模型中心里的云端 API 模型或本机已启动的开源模型，回答支持标题、加粗和列表排版，对话按登录账号保存在本地 SQLite。

## 运行方法

需要 Python 3.10+ 和 Node.js 20+。首次运行先编译前端，再启动后端服务：

```powershell
cd frontend
npm install
npm run build
cd ..
python app.py
```

启动后浏览器打开 `http://127.0.0.1:8765`，注册或登录即可进入。前后端联调时可以另开终端运行 `cd frontend; npm run dev`（端口 `5173`，`/api` 会转发到 `8765`）。

### 接入本机开源大模型（可选）

后端调用本地模型时默认请求 `http://127.0.0.1:11434/api/chat`（可用环境变量 `NUTRI_OLLAMA_URL` 改地址），直接用 Ollama 即可。

如果想直接跑 Hugging Face 开源权重，仓库里带了轻量推理脚本 `tools/local_llm_server.py`（基于 PyTorch、Transformers、PEFT 和 bitsandbytes），支持加载本地缓存的 `FoodyLLM-8B`、`FoodSEM-LLM`、`food-Qwen2-VL-2B`、`Qwen2.5-7B-Instruct` 和 `Llama-3-8B-Instruct`：

```powershell
python tools/local_llm_server.py
```

服务起好后刷新网页，在问答或定制页选中这几个模型时，下拉框下方会提示本地 GPU 服务已就绪，可直接调用。

### 测试与评测脚本

```powershell
# 后端单元测试（33 项）
python -m unittest discover -s tests -v

# 5 个开源模型在 5 组营养与问答任务上的本地 GPU 实测
python tools/run_nutrition_llm_eval.py
```

## 数据文件格式

- 四元组文件（CSV/JSON）：必填列为 `head`、`relation`、`tail`、`confidence`（0 到 1 之间），可选列为 `evidence`、`source`、`head_type`、`tail_type`，样例见 `templates/食材知识三元组.csv`。
- 营养表与食谱表：参考 `templates/ingredients.csv`（每 100 g 六项营养值）和 `templates/recipe_parts.csv`（整道菜可食部克数与份数），在“营养数据管理”页成对上传即可。
- 计算口径：长尾食材按当前食谱出现频次的第 25 百分位判定；推荐总分按营养匹配 70%、偏好与图谱补全 30% 计算，忌口食材严格过滤；所有营养数值都由后端按克重算死，不由大模型估算。

## 主要目录与文件

- `app.py`：HTTP 服务与接口路由
- `auth.py`：登录注册、会话和对话存储
- `model_service.py`：大模型中心数据表与增删改查
- `kg_service.py`：四元组格式检查、数据管理与图谱查询
- `prediction_service.py`：食材搭配预测（共享邻居与共同搭配伙伴推理）
- `core.py`、`generator.py`：营养核算、长尾补全、推荐排序与克重优化
- `diy_confidence.py`：自拟食谱的搭配证据支持分与营养验算
- `assistant_service.py`：需求解析、关系子图、RAG 定制生成与多轮问答
- `frontend/`：Vue 3 前端源码
- `tests/`：单元测试
- `tools/`：本地 GPU 推理服务、多模型评测与说明书生成脚本
- `docs/基于营养知识图谱与大语言模型的个性化食谱推荐系统_使用说明书.pdf`：最新版系统使用说明书（含 `.docx`）

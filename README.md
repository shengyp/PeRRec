# 基于营养知识图谱与大语言模型的个性化食谱推荐系统

本系统是一个结合**营养知识图谱（长尾知识补偿）**、**六项营养精确验算**与**大语言模型（云端 API + 本地营养领域/通用开源模型）**的 Web 应用。前端采用 Vue 3 + Vite + TypeScript + Vuetify，后端采用 Python 标准库 HTTP 服务与 SQLite。

## 一、五大核心功能模块

1. **大模型中心**：统一管理云端 API 模型（7 个）与本地部署模型（18 个），内置 8 个营养/食品领域开源模型条目（`FoodyLLM-8B`、`FoodSEM-LLM`、`KERL-Nutri`、`Food-R1`、`food-Qwen2-VL-2B`、`FoodLMM`、`NutriGen-Llama3-8B`、`FoodSky`），支持按名称/来源筛选及添加、编辑、删除配置，可用模型实时同步至定制与问答模块。
2. **营养食谱知识管理**：下设**用户营养知识管理**、**营养数据管理**与**知识图谱可视化**三个子页。支持 CSV/JSON 格式营养知识四元组上传与逐行格式校验、数据集切换/重命名/删除、四元组记录维护与统计分布图表；支持食材营养表与食谱组成表导入及 USDA 标准食材目录检索；支持力导向与环形两种布局查看 1–2 跳实体关联与原文依据。
3. **个性化营养食谱推荐**：下设**个性化食谱推荐**与**食材搭配预测**两个子页。支持通过预设人群画像模板或表单设定六项营养目标、偏好食材（含长尾标注）与严格忌口排除，并辅助支持一句话快速解析填入；推荐结果上方直接展示参与排序的营养知识图谱补全推理路径，同步渲染 Top-5 推荐列表与食谱—食材—营养关系图；约束过严未命中时自动展示差距诊断并一键导流至食谱定制模块。食材搭配预测支持双向共享邻居与共同搭配伙伴推理，并可一键带入食谱推荐。
4. **个性化营养食谱定制**：下设**智能克重与AI定制**、**自拟配方评分评估**与**食谱效果对比**三个子页。支持按营养目标自动优化或拖动滑块手动微调食材克重、逐项验算六项营养后调用所选大模型生成定制食谱；自拟配方支持自由组合食材与克重，同步检索系统食谱库与营养知识图谱计算搭配支持分与营养目标匹配分。
5. **个性化营养食谱问答**：左侧历史对话、中间多轮问答（支持 Markdown 排版渲染）、右侧候选食谱回答依据三栏工作台。支持实时切换大模型中心内的云端模型与本地已就绪开源模型（如 `Qwen2.5-7B-Instruct`、`FoodyLLM-8B`、`FoodSEM-LLM` 等），按账号保存并检索历史会话。

## 二、快速启动

### 1. 启动 Web 系统（Python 3.10+ / Node.js 20+）

```powershell
cd frontend
npm install
npm run build
cd ..
python app.py
```

启动后访问 `http://127.0.0.1:8765`，注册或登录账号即可进入工作台。开发模式可同时运行 `python app.py` 与 `cd frontend; npm run dev`（`http://127.0.0.1:5173`，`/api` 自动代理至后端）。

### 2. 启动本机开源大模型 GPU 推理服务（可选）

系统后端调用本地模型默认请求 Ollama 兼容接口 `http://127.0.0.1:11434/api/chat`（可通过环境变量 `NUTRI_OLLAMA_URL` 自定义）。

除直接接入 Ollama 外，仓库提供了基于 PyTorch + Transformers + PEFT + bitsandbytes 的轻量本地 GPU 服务脚本 `tools/local_llm_server.py`，可直接加载本地缓存的 Hugging Face 权重（`FoodyLLM-8B`、`FoodSEM-LLM`、`food-Qwen2-VL-2B`、`Qwen2.5-7B-Instruct`、`Llama-3-8B-Instruct`）供前端实时调用：

```powershell
python tools/local_llm_server.py
```

服务就绪后，刷新页面并在**个性化营养食谱问答**或**智能克重与AI定制**中选中对应本地模型，界面会提示“本地 GPU 服务已就绪，可直接实时推理”。

### 3. 运行本机 5 模型评测脚本与单元测试

```powershell
# 运行全部后端单元测试（33 项）
python -m unittest discover -s tests -v

# 运行 5 个开源模型 × 5 组营养与问答任务实测（需本机 GPU）
python tools/run_nutrition_llm_eval.py
```

## 三、营养与问答数据格式说明

- **营养知识四元组（CSV / JSON）**：必需字段 `head`、`relation`、`tail`、`confidence`（0–1 之间）；可选字段 `evidence`、`source`、`head_type`、`tail_type`，示例见 `templates/食材知识三元组.csv`。
- **食材营养表与食谱组成表**：参考 `templates/ingredients.csv`（每 100 g 六项营养值）与 `templates/recipe_parts.csv`（整道食谱可食部克数与份数），可在**营养数据管理**页面成对导入或上传 JSON。
- **营养计算与长尾补全规则**：长尾食材按食谱中出现频次的第 25 百分位划分；推荐分数综合营养偏差（70%）与口味/图谱补全偏好（30%），忌口食材为硬约束排除；所有食谱营养数值均由后端确定性验算锁定，知识图谱推断边与真实共现边严格区分展示。

## 四、项目目录

```text
├── app.py                              # Python HTTP 服务与 API 路由
├── auth.py                             # 用户认证、会话与私有对话记录
├── model_service.py                    # 大模型中心（SQLite，含 8 个营养领域模型）
├── kg_service.py                       # 营养知识四元组校验、管理与图谱探索
├── prediction_service.py               # 食材搭配预测（双向共享邻居 + 共同伙伴二跳推理）
├── core.py                             # 营养核算、长尾统计、知识补偿与食谱推荐引擎
├── generator.py                        # 食谱克重坐标优化与六项营养验算
├── diy_confidence.py                   # 自拟食谱搭配证据支持分与营养评估
├── assistant_service.py                # 个性化需求解析、KG 子图构建、RAG 生成与多轮问答
├── csv_import.py / foodcom_service.py  # CSV 导入与外部食谱索引兼容支持
├── frontend/                           # Vue 3 + TypeScript + Vuetify 前端源码
│   └── src/components/                 # 五大模块页面组件（含 RecipeCustomizePanel 等）
├── templates/                          # 食材营养表、食谱组成表与四元组上传模板
├── tests/                              # 33 项后端单元测试
├── tools/                              # 本地 GPU 推理服务、评测脚本与说明书生成脚本
└── docs/                               # 最新版《使用说明书》（DOCX/PDF）与界面截图
```

## 五、配套文档

- 最新版系统使用说明书：`docs/基于营养知识图谱与大语言模型的个性化食谱推荐系统_使用说明书.pdf`（及 `.docx`）
- 开源营养大模型本地调用评测工具：`tools/run_nutrition_llm_eval.py`、`tools/build_llm_eval_report.py`

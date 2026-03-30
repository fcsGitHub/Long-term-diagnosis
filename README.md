# 面向长程随访的神经系统疑难病辅助判读系统

AI 辅助医生对神经系统疑难病患者进行长程随访分析，生成动态追问建议。**本系统仅辅助医生决策，不提供自动诊断。**

## 前置条件

- Docker 和 Docker Compose（推荐 Docker Desktop）
- LLM API Key（支持 OpenAI / Anthropic Claude / 阿里云 Qwen / DeepSeek）

## 快速启动

**1. 配置 API Key**

```bash
cp .env.example .env
# 编辑 .env，填写 LLM_API_KEY
```

**2. 启动所有服务**

```bash
docker compose up -d --build
```

**3. 访问应用**

| 服务 | 地址 |
|------|------|
| 前端界面 | http://localhost:3000 |
| 后端 API | http://localhost:8000 |
| API 文档 | http://localhost:8000/docs |

首次启动约需 1-2 分钟（构建镜像 + 数据库初始化 + 种子数据导入）。

**4. 停止服务**

```bash
docker compose down        # 停止但保留数据
docker compose down -v     # 停止并删除数据
```

## 本地开发

```bash
# 后端 (需要 Python 3.12+)
cd backend
pip install -r requirements.txt
alembic upgrade head
python scripts/seed_data.py
uvicorn app.main:app --reload

# 前端 (需要 Node 20+)
cd frontend
npm install
npm run dev
```

访问 http://localhost:5173（开发服务器，支持热更新）。

# X-Reply-Roulette v0.1

面向 AI 工具玩家、独立开发者与科研人的极简「今日可互动好帖抽盲盒」小站。  
**核心原则**：绝不做“一键生成 AI 水评”，只提供高潜原帖 + 一句话「讨论/纠偏切入提示」，点击直接跳去原帖由真人手写回复。

## 目录结构

```text
x-reply-roulette/
├── .env.example                 # 环境变量模板（OpenAI 兼容接口配置）
├── seeds.json                   # 精选 RSS 源、手动帖子池，以及展示用 new_members
├── requirements.txt             # 零第三方强制依赖（Python 3.10+ 标准库即可运行）
├── scripts/
│   └── fetch_and_enrich.py      # 采集、去重、LLM 打标，并同步 public/data/feed.json 与 new_members.json
└── public/
    ├── index.html               # 单页静态前端
    ├── app.js                   # 抽盲盒、筛选、空格快捷键与 localStorage 去重计数
    └── data/
        ├── feed.json            # 静态帖子数据
        └── new_members.json     # 最新入池博主（由 seeds.json 生成，仅展示）
```

## 快速开始

### 1. 配置环境变量
```bash
cp .env.example .env
# 如需真实调用大模型，在 .env 中填入 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL
```

### 2. 生成数据（支持离线 Mock 与真实拉取）
```bash
# 离线 Mock 模式（不发外网、不消耗 API Key，适合快速验证）
python3 scripts/fetch_and_enrich.py --mock

# 真实拉取 RSS + 合并 seeds.json 中的 X 帖子（未填 LLM_API_KEY 时自动走规则兜底）
python3 scripts/fetch_and_enrich.py
```

### 3. 本地预览
```bash
cd public && python3 -m http.server 8080
```
浏览器打开 `http://localhost:8080`。

### 4. 新增「最新入池博主」
分类筛选条上的「🆕 新入池」头像组只做展示，**不会**改变抓取名单，也不需要新的 API / 密钥。

在 `seeds.json` 的 `new_members` 数组里追加一条即可：

```json
{
  "handle": "ccllccllcl",
  "name": "joguray",
  "joined_at": "2026-12-30",
  "note": "可选备注",
  "recommended_by": "可选推荐人"
}
```

- `handle`：X 用户名，不要带 `@`
- `name`：展示名
- `joined_at`：入池日期，格式 `YYYY-MM-DD`
- `note` / `recommended_by`：可选

页面在筛选条右侧展示按日期排序的最多 **3** 位最新入池博主头像；超过 3 位时显示 `+N`。改完后运行下面任一命令，把名单同步到静态页：

```bash
# 只同步展示名单，不抓取、不改 feed.json
python3 scripts/fetch_and_enrich.py --sync-members

# 或等下一次正式抓取，脚本会一并写出 public/data/new_members.json
python3 scripts/fetch_and_enrich.py
```

数组为空时，该头像组会自动隐藏。

---

## 甲骨文 VPS 部署指南

### 1. Crontab 定时任务（每天运行 3 次：08:00 / 14:00 / 20:00）
```bash
crontab -e
```
添加：
```cron
0 8,14,20 * * * cd /home/ubuntu/x-reply-roulette && /usr/bin/python3 scripts/fetch_and_enrich.py >> /home/ubuntu/x-reply-roulette/cron.log 2>&1
```

### 2. Nginx 静态站点配置示例
新建 `/etc/nginx/sites-available/x-reply-roulette`：
```nginx
server {
    listen 80;
    server_name your-domain.com;

    root /home/ubuntu/x-reply-roulette/public;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    location /data/ {
        add_header Cache-Control "no-cache, must-revalidate";
    }
}
```
启用并重载：
```bash
sudo ln -s /etc/nginx/sites-available/x-reply-roulette /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

### 3. Caddy 配置示例（自动 HTTPS）
```caddyfile
your-domain.com {
    root * /home/ubuntu/x-reply-roulette/public
    file_server
    encode gzip
}
```

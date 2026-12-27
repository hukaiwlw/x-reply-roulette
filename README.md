# X-Reply-Roulette v0.1

面向 AI 工具玩家、独立开发者与科研人的极简「今日可互动好帖抽盲盒」小站。  
**核心原则**：绝不做“一键生成 AI 水评”，只提供高潜原帖 + 一句话「讨论/纠偏切入提示」，点击直接跳去原帖由真人手写回复。

## 目录结构

```text
x-reply-roulette/
├── .env.example                 # 环境变量模板（OpenAI 兼容接口配置）
├── seeds.json                   # 精选 RSS 源与手动/公开 X 帖子池
├── requirements.txt             # 零第三方强制依赖（Python 3.10+ 标准库即可运行）
├── scripts/
│   └── fetch_and_enrich.py      # 采集、去重、LLM 打标与输出 public/data/feed.json
└── public/
    ├── index.html               # 单页静态前端
    ├── app.js                   # 抽盲盒、筛选、空格快捷键与 localStorage 去重计数
    └── data/
        └── feed.json            # 静态数据文件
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

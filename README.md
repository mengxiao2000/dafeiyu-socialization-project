# Dafeiyu Socialization Lab（大肥鱼社会化实验室）

[访问大肥鱼社会化实验室](https://mengxiao2000.github.io/fishatlas/) · [推荐资源](https://github.com/mengxiao2000/fishatlas/issues/new?template=resource.yml) · [维护记录](https://github.com/mengxiao2000/fishatlas/actions/workflows/catalog.yml)

独立、非官方的大肥鱼智能体养成资源库。可按人格、记忆、情感、成长、社会、表达筛选，按功能或仓库搜索，并同时对比最多四个项目。收藏只保存在当前浏览器。分类方法将学习与自主行动分别编码，保留七个可核查的维度。

## 数据与审核

- 初始快照由公开仓库文档生成。每天北京时间 10:17（UTC 02:17）由 GitHub Actions 在云端检索公开 GitHub 项目和带有 `resource-submission` 标签的开放 Issue。只读取投稿中的仓库地址。仓库内容和模型输出均按不可信数据处理，程序不会安装或运行被收录项目。
- 每次最多检查 35 个项目、尝试 12 次审核，每项最多两次模型请求。首次分类后用同一模型发起独立复核请求，核查固定版本的 README 行号和原文。证据不足暂缓，网络或格式错误保留上一版。文档双审不保证功能、安全或兼容性。
- `main/data` 是首次启动快照。运行数据在 [catalog-data 分支](https://github.com/mengxiao2000/fishatlas/tree/catalog-data/data) 中持久化。每轮由 main 更新分类代码本，验证通过后提交数据并部署。站点仅展示 seed、approved 记录。[在线 JSON](https://mengxiao2000.github.io/fishatlas/catalog.json) 可查看当前目录。
- 仓库和 Issues 公开。请勿提交个人资料、密钥、聊天记录或私有记忆。发现问题请附公开来源并[提交纠错](https://github.com/mengxiao2000/fishatlas/issues/new)。

## 检索范围与简介

19 条 GitHub 检索式覆盖社区别称和七个功能维度。每条取按更新排序的前 100 项，另轮查最多 7 个历史结果页。受 GitHub 搜索上限约束，单条检索式最多能访问前 1,000 项。4 条 npm 查询每条取前 100 个包，只提取相关的 GitHub 仓库地址。开放投稿读取最近 100 条带标签的 Issue。以上来源均可能遗漏项目。检索覆盖情况见[更新日志](https://mengxiao2000.github.io/fishatlas/updates/)。

队列按仓库地址去重，检查时按 GitHub 仓库编号识别改名。优先处理新投稿，随后安排最多 12 个既有项目轮查，交错检查大肥鱼相关候选和周边工具。README、清单和描述等未变时复用双审结果，只更新元数据。每轮预算有限，目录不会在一天内全部复核。手动触发时选中 discovery_only 可以仅刷新检索和队列，不产生模型请求。

仓库名直接采用 GitHub 原始大小写。首批 24 条使用场景由公开文档改写，记录于 data/synopses.json，仅匹配原审核签名时生效。后续文档变化经模型复核后自动使用新简介。鲸鱼娘插画由 AI 原创生成，采用社区常见的蓝发、鲸鳍和鲸尾设计。

## 本地运行

Python 3.9+，仅依赖标准库。用以下命令构建初始快照，或用 `--data` 指向最新的数据目录。

```sh
python3 -m unittest discover -s tests
python3 scripts/maintain.py --dry-run
python3 scripts/build.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory dist
```

浏览 http://127.0.0.1:8000/ 。

## 在其他仓库部署

在 GitHub Pages 选择 GitHub Actions，开启 Issues，创建 `resource-submission` 标签。将 `SITE_URL` 变量设为站点根地址。推送 main 只构建发布。首次发布从 data 初始化 catalog-data 分支。

需要自动审核时，在 Actions Secrets 配置 `DEEPSEEK_API_KEY`，在 Variables 配置 `DEEPSEEK_MODEL`（默认 deepseek-flash）。定时或手动运行 Cultivation catalog 会使用额度。删除该密钥可暂停后续模型调用并保留快照。请按需调整工作流中的审核上限。请勿将密钥写入源码、日志或构建产物。

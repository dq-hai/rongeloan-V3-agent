# 本地智能服务及检索评测

使用 Python 3.12。基础运行环境复用 V3 虚拟环境，额外依赖独立安装。从项目根目录运行。在未启动服务时更新本机 Qdrant 索引，远端部署可指定 RONG_QDRANT_URL 和 RONG_QDRANT_KEY。索引默认在 .local/qdrant。

```powershell
$py = "v3/.venv/Scripts/python.exe"
& $py -m pip install --target .local/ai-packages -r ai-service/requirements.lock
& $py ai-service/download_models.py
$env:PYTHONPATH=(Resolve-Path .local/ai-packages).Path+';'+(Resolve-Path ai-service).Path
& $py ai-service/documents.py --demo
& $py tests/ai_health.py
& $py tests/documents_smoke.py
& $py tests/retrieval_smoke.py
```

RONG_AI_KEY 由环境注入，至少 32 位随机字符。运行 scripts/start-ai.ps1 后监听 127.0.0.1:8001，GET /health 区分文件存在和模型已加载。权重来自 ModelScope 上 Xenova 发布的 bge-small-zh-v1.5 和 bge-reranker-base 量化 ONNX。按仓库摘要核对后加载，本地 Qwen3-0.6B 使用 V3 已有 GGUF 与固定校验值。

## 导入资料

使用 documents.py --manifest 指向可信本地 JSON 清单。每条指定 file、code、title、version、scope 和可选的 start、end、published。资料位于清单目录内，文档编号全局唯一。相同编号会更新，撤下时明确提交 published=false。demo 使用 V3 六条演示说明，独立于正式资料。PDF 按页、Word 按内容块、Excel 按行、JSON 按记录定位。超过 400 字切片重叠 60 字。空白 PDF 页含图片时尝试 OCR，结果需复核。

## 2026-12-20 检索评测

CPU 推理，Qdrant 本地模式，六条演示知识，另加入过期和越权样本。使用同一组固定问题，预热一次。分数阈值因有无重排而不同，对比的是两种完整配置。初次测试中“银行进出账记录”位列第三，增加外部同义词映射后复测。样本参与调优，不能作为独立准确率评估。

| 预期条款 | 未重排首条 | 重排后首条 | 重排后耗时 ms |
| --- | --- | --- | ---: |
| 经营流水补件 | 空 | OPS-01 | 192.5 |
| 现金流核验 | OPS-02 | OPS-02 | 202.3 |
| 复核人员 | 空 | OPS-03 | 193.4 |
| 利息与增信费 | OPS-04 | OPS-04 | 212.7 |
| 逾期跟进 | OPS-05 | OPS-05 | 199.5 |
| 规则阈值 | 空 | OPS-06 | 183.2 |

首条命中由 3/6 变为 6/6。单次预热后耗时范围从 4.3–6.1 ms 变为 183.2–212.7 ms。无关问题返回空，权限不足或过期条款未返回。关键词部分目前对小语料扫描，生产规模需再压测并引入倒排索引。

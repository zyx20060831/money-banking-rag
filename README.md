# 息差与规模｜银行年报对读

2025 年，宁波银行净息差降了 12 个基点，利息净收入反而增加 51.68 亿元。中国银行净息差降了 14 个基点，利息净收入减少 82.29 亿元。两家银行的生息资产都在增长，差别在哪儿？

[用户手册（PDF）](docs/用户手册.pdf) · [下载试运行视频（MP4，约 84 秒）](https://github.com/zyx20060831/money-banking-rag/raw/refs/heads/main/docs/demo.mp4) · [技术说明](技术说明文档.md) · [资料来源](资料来源.md)

## 运行

推荐 Python 3.11–3.13。将项目下载并解压，在项目目录打开终端。第一次使用先安装依赖，以后只需执行第二行。

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

打开“息差与规模”，选择“对调两行增速”。只交换日均生息资产增速，保留各自的净息差，两家银行的利息净收入都会超过上年。切到“截图核对”，还可以试试直接用年报印出的两位小数计算，会不会把增收算成减收。

测算和读图在本机完成，随附年报请保留原文件名。

## 查报告原文

把要查的 PDF 放在项目目录，在另一个终端执行以下命令，刷新网页后进入“报告问答”选择文档。

```powershell
python -m annual_report_rag build --pdf-dir . --data-dir data
```

网页默认只查原文。需要生成回答时，将 `.env.example` 复制为 `.env`，填写模型服务信息，再在网页勾选模型回答。不要分享含密钥的配置文件。

也可以在命令行搜索或批量运行[银行题库](annual_report_questions.txt)和[宏观题库](macro_questions.txt)。`search` 只检索本地文件，`ask` 和 `batch` 在配置模型后会把问题和报告片段发给该服务。

```powershell
python -m annual_report_rag search --document "宁波银行" --query "贷款收益率和存款付息率分别下降多少？"
python -m annual_report_rag batch --document "2025年第四季度" --questions macro_questions.txt --output output/宏观问答.md
```

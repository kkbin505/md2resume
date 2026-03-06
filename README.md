# Resume Tailor & PDF Generator

这是一个使用 OpenAI API 自动根据职位描述（JD）优化简历并生成 PDF 的脚本。

## 功能
- 从 `input/` 目录读取 `master_resume.md` 和职位描述文件（`.txt`）。
- **自动检测公司名**：脚本会自动分析 JD 并提取公司名称，用于命名输出文件。
- 调用 OpenAI API (或兼容接口) 进行简历润色。
- 在 `output/` 目录生成优化后的 `resume_公司名.md`。
- 在 `output/` 目录生成高质量的 `resume_公司名.pdf`。

## 安装步骤

1. **克隆仓库或下载文件**
2. **安装 Python 依赖**
   ```bash
   pip install -r requirements.txt
   ```
3. **配置环境变量**
   - 复制 `.env.example` 并重命名为 `.env`。
   - 填入你的 `OPENAI_API_KEY` 和 `OPENAI_BASE_URL`。
4. **准备输入文件**
   - 将你的简历放在 `input/master_resume.md`。
   - 将职位描述放在 `input/job_description.txt` (或任何 `.txt` 文件)。
5. **运行脚本**
   ```bash
   python tailor_resume.py
   ```

## 注意事项 (Windows 用户)
`weasyprint` 在 Windows 上可能需要安装 GTK+ 运行时环境。
如果运行时报错找不到 DLL，请参考 [WeasyPrint 文档](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#windows) 安装 GTK。

## 自定义
- 你可以修改 `tailor_resume.py` 中的提示词 (Prompt) 以获得不同的润色风格。
- 你可以修改脚本中的 CSS 样式来调整 PDF 的外观。
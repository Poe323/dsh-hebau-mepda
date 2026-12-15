# 发布说明

本目录用于发布到 DSH 的**自定义插件索引**。公开仓库：

```text
https://github.com/Poe323/dsh-hebau-mepda
```

当前包名：`dsh-hebau-mepda`  
当前版本：`5.1.0`  
当前方案：**Public GitHub 仓库 + Git 源索引**。

## 1. 首次推送

本目录所在的插件包需要先创建公开 GitHub 仓库并推送：

```powershell
git init
git add .
git commit -m "dsh-hebau-mepda 5.1.0"
git branch -M main
git remote add origin https://github.com/Poe323/dsh-hebau-mepda.git
git push -u origin main
```

注意：如果本机没有安装 Git，先安装 Git for Windows，或者用 GitHub Desktop 上传。

## 2. 填写索引中的 Git commit

`index.json` 的版本源当前是：

```json
"source": {
  "type": "git",
  "url": "https://github.com/Poe323/dsh-hebau-mepda.git",
  "commit": "REPLACE_WITH_40_CHARACTER_COMMIT_SHA"
}
```

首次推送后执行：

```powershell
git rev-parse HEAD
```

把输出的 **40 位完整 commit SHA** 填进 `publish/index.json` 的 `commit` 字段。注意：

- 必须使用完整 40 位 SHA
- 不能写分支名、tag 或短 SHA
- 插件 `package.json` 在仓库根目录，因此不需要 `path`
- 以后每次发布新版本，都更新 `version`、`publishTimestamp` 和 `commit`

## 3. 托管索引

公开仓库可以使用 jsDelivr CDN 地址（国内通常比 raw.githubusercontent.com 更稳定）：

```text
https://cdn.jsdelivr.net/gh/Poe323/dsh-hebau-mepda@main/publish/index.json
```

也可以开启 GitHub Pages，把 `publish/` 作为静态站点目录，或上传到任意 HTTPS 静态站点。

如果网络能直接访问 GitHub，也可以使用 Raw 地址：

```text
https://raw.githubusercontent.com/Poe323/dsh-hebau-mepda/main/publish/index.json
```

`index.json` 和 `icons/` 必须保持相对位置：

```text
publish/index.json
publish/icons/dsh-hebau-mepda.svg
```

## 4. 用户安装

DSH 当前版本没有默认的第三方集中商店。用户需要在：

```text
Plugins → Discover → Add index source
```

添加索引 URL，例如：

```text
https://cdn.jsdelivr.net/gh/Poe323/dsh-hebau-mepda@main/publish/index.json
```

然后安装 `dsh-hebau-mepda`。

也可以使用随包插件包本地安装：

```text
dsh-hebau-mepda-5.1.0.tgz
```

## 5. 便携运行环境包

约 2.15 GB 的便携环境包**不要放入 Git 仓库**。请放在天翼云盘家庭空间，由成员下载到本地后运行 `setup.ps1`：

```text
runtime/
dsh-hebau-mepda-5.1.0.tgz
setup.ps1
README.md
```

环境包会提供：

- `pylib` / `pylib_gpu`
- R 与 R 包
- `setup.ps1` 自动安装及旧版本清理

## 6. 用户是否需要文献库

**不需要。** 插件包不包含 `kb.sqlite`、PDF 文献库或 OCR 正文。首次使用时会自动创建：

```text
%DSH_HOME%\literature-workbench
```

## 7. 发布前检查

- `literature_doctor` 工具确认数据目录和依赖状态
- `node --check` 和 Python 编译检查
- 在干净 `DSH_HOME` 下验证首次启动
- 不把本机 `info-assistant`、文献库路径、PDF、`pylib`、凭据或个人敏感信息写进公开仓库
- 公开仓库需包含 `LICENSE`（MIT）和 `README.md`
- `publish/index.json` 的 `commit` 必须与 GitHub 上实际存在的提交一致

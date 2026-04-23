# 🌸 MiMo TTS Studio

基于 **MiMo-V2.5-TTS** API 的 Windows 语音合成桌面客户端。

支持文字转语音、风格控制、音色克隆，一键生成高质量语音。

---

## ✨ 功能特性

- **文字转语音** — 输入文字，一键合成自然语音
- **风格预设** — 17 种预设风格（温柔、开心、悲伤、诗意、方言等）
- **自定义风格** — 任意自然语言描述风格（"慵懒 刚睡醒"、"深情款款 语速慢"）
- **音色克隆** — 导入 5-15 秒声音样本，克隆任意音色
- **实时播放** — 内置播放器，即生成即播放
- **文件保存** — 导出标准 WAV 文件（24kHz, 16-bit, 单声道）
- **历史记录** — 自动保存最近生成记录，双击回放
- **一键打包** — 打包为单个 .exe，无需安装 Python

---

## 🚀 快速开始

### 方式一：直接运行（需要 Python）

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 运行
python app.py
```

### 方式二：打包为 .exe（Windows）

```bash
# 双击 build.bat 或在命令行运行：
build.bat
```

打包完成后，`dist/MiMo TTS Studio.exe` 就是独立可执行文件。

---

## ⚙ 配置

首次运行需要配置 **API Key**：

1. 点击右上角 **⚙ 设置**
2. 输入从 MiMo 开放平台获取的 API Key
3. API 地址默认为 `https://api.xiaomimimo.com/v1/chat/completions`
4. 点击保存

配置文件保存在：`~/.mimo-tts-studio/config.json`

---

## 🎨 风格指南

| 类别 | 示例 |
|---|---|
| 情绪 | 开心 / 悲伤 / 生气 / 平静 |
| 语速 | 语速慢 / 语速快 / 悄悄话 |
| 角色 | 像个大将军 / 像个小孩 / 孙悟空 |
| 方言 | 东北话 / 四川话 / 台湾腔 / 粤语 |
| 组合 | 慵懒 刚睡醒 / 撒娇 夹子音 / 深情款款 语速慢 |

---

## 📁 项目结构

```
mimo-tts-studio/
├── app.py              # 主程序（GUI + TTS 引擎 + 播放器）
├── requirements.txt    # Python 依赖
├── build.bat           # Windows 打包脚本
└── README.md           # 本文件
```

---

## 🔒 隐私说明

- API Key 保存在本地 `~/.mimo-tts-studio/config.json`
- 声音样本仅在克隆时发送至 MiMo API，不会被本程序存储
- 生成的音频文件保存在本地
- **注意**：声音数据会发送至小米 MiMo 服务器，请参阅小米隐私政策

---

## 📋 系统要求

- Windows 10/11（打包后）
- 或 Python 3.8+（源码运行）
- 网络连接（调用 MiMo API）

---

## License

MIT

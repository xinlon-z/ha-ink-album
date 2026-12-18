# 墨水相框 · Ink Album

在 Home Assistant 侧边栏管理一块 400 × 300 黑白红电子纸。设备唤醒并上报温湿度后，应用在 HA 主机上合成照片、日期、时间和本次读数，通过 ESPHome 加密 API 发送两层点阵。

[![添加到 Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fxinlon-z%2Fha-ink-album)

## 安装

需要带应用商店的 Home Assistant、amd64 或 aarch64 主机，以及支持本项目点阵协议的 ESPHome 设备。

1. 在「设置 → 应用 → 安装应用 → 右上角菜单 → 存储库」添加 `https://github.com/xinlon-z/ha-ink-album`。
2. 在 Ink Album 下安装「墨水相框」。首次安装会在主机构建镜像，需要网络连接。
3. 核对 [应用配置和迁移说明](album/DOCS.md)，启动并打开「在侧边栏显示」。已有本地版的用户请先阅读迁移说明。
4. 在相框页面确认已连接 HA，点击「启用相框」。设备下次正常唤醒时更新屏幕。

## 显示与播放

| 版式 | 取景 | 信息栏 |
| --- | --- | --- |
| B1 | 400 × 254 | 白底、红色图标、时间分隔线 |
| B2 | 400 × 300 | 45% 透明浮层、黑色图标 |

支持多选上传、拖动和双指缩放、旋转、调整红色强度及三色预览。多尺度直接搜索将照片转换为黑白红像素。顺序和随机播放都在收到设备刷新完成回执后推进。可指定下一张。

## 更新方式

HA 商店从默认分支读取 [应用版本](album/config.yaml)。维护者更新版本号和 [变更记录](album/CHANGELOG.md) 后推送，用户在 HA 检查更新并安装。仅创建 GitHub Release 不会更改商店版本。HA 更新应用时会重新构建容器。应用数据库位于持久化目录 `/data/album.sqlite`，升级前请备份。

[ESPHome 配置](e-paper-42.yaml) 是定制驱动板参考，保留 ESPHome 原生 OTA。应用更新不会刷写 ESP32。请核对 GPIO 映射并在 ESPHome 的 secrets.yaml 中设置所有 !secret 引用。不要将编译后的固件发布到 GitHub。

## 开发

需要 Python 3.11+、C++17 和 DejaVu Sans 字体（macOS 使用 Avenir Next）。以下命令在仓库根目录执行。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r album/requirements.txt Jinja2 PyYAML
python package_album.py
python test_album.py
python test.py
python album/server.py
```

本地预览地址为 http://127.0.0.1:8099 ，离线模式不会向设备发图。打包输出位于 dist/ink_album.tar.gz。测试使用临时相册，校验两种版式、上传、排序、轮播与设备报文。CI 另从 album 目录构建镜像。

样片来自 [scikit-image](https://scikit-image.org/docs/stable/api/skimage.data.html)，转存为 JPEG。coffee 由 Rachel Michetti 拍摄，chelsea 由 Stefan van der Walt 拍摄，两者均为 CC0。astronaut 为 NASA 的 Eileen Collins 公共领域照片。

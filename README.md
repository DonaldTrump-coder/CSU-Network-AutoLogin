# CSU Auto Connect

针对中南大学的校园网自动登录工具，防止回家断网后需要手动认证登录。
支持实验室/电信/联通/移动/校园网。  (联通、移动未测试)
<p align="center">
  <img width="360" alt="CSU Auto Connect 界面" src="assets/ui.png" />
</p>

## 下载与安装
1. 从 Release 下载 `csu_auto_connect-vX.Y.Z-windows-x64.zip`
2. 解压后双击 `csu_auto_connect.exe` 运行


## 使用方法
1. 打开软件后填账号/密码
2. 选择网络类型
3. 点 `保存配置`
4. 点 `开始`

窗口会缩到托盘，托盘右键可“打开设置 / 立即登录 / 退出”。

### 启动时的认证校验

点击“启动服务”后，软件先向门户提交账号密码；只有收到明确的认证成功响应，
才显示服务启动成功。账号密码被拒绝时会停止启动并显示错误，修改后可以重新启动。
网络超时、取不到 IP 等问题会显示对应原因，不会直接当作密码错误。

如果当前 IP 已在线，门户可能直接返回“已经在线”，并未检查本次输入的密码。
这种情况会显示“未启动：密码尚未验证”；请先在认证网页手动注销，再启动软件。
软件不会自动注销当前网络。

门户会话在线不代表外网可用。运行时若门户返回“已经在线”但外网仍未连通，
软件会提示检查网络类型，并继续定时检测、重试，不会用门户在线状态跳过重连。
使用运营商网络时，请选择电信、联通或移动；“校园网”会提交不带运营商后缀的账号。

## 开发、测试与打包（Windows）

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e . pyinstaller
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\run.ps1
.\build.ps1 -NoOpen
.\.venv\Scripts\python.exe tests\smoke_exe.py dist\csu_auto_connect\csu_auto_connect.exe
```

打包脚本优先使用项目的 `.venv`，并通过 `packaging/csu_auto_connect.spec`
排除环境中与 Windows 系统 ICU API 不兼容的 `icuuc.dll`，避免 QtCore 加载失败。
请复制完整的 `dist/csu_auto_connect` 文件夹，包含 `_internal`。

自动模式现在校验联网探测接口的固定响应内容，不再把任意 HTTP 200 页面当作在线，
也不会跟随认证重定向。测试覆盖模拟在线一周后掉线、IP 变化、暂时无法获取 IP、
认证失败后重试，以及恢复联网后停止重复认证。模拟时间测试不代表真实运行一周。
探测接口均不可达时会进入重连流程。

`--smoke-test` 用于打包后的启动检查：忽略保存的账号配置、不启动联网服务，
打开界面后自动退出。CI 在打包前运行回归测试，打包后检查真实 EXE 的启动和退出。

# 掼序 · Guandan

掼蛋积分编排工具。录入队伍和每桌成绩，自动编排下一轮、安排轮空并更新排名，赛后可导出 Excel。

![掼序赛事录分界面](docs/screenshots/round.png)

## 本地运行

安装 Python 3.10 或更高版本，在项目目录运行以下命令。无需安装第三方依赖。

```bash
python3 server.py --port 65400
```

1. 首次启动时，在终端设置管理员账号和密码。
2. 打开[管理页](http://127.0.0.1:65400/admin)，登录并生成一张「可管理」凭证。
3. 在[赛事首页](http://127.0.0.1:65400/)输入凭证，新建比赛。观赛者可使用「只读」凭证。

## 离线使用

直接打开 `web/index.html` 即可在本机编排、录分和查看排名。数据只保存在当前浏览器，凭证管理和 Excel 导出需启动 Python 服务。

## 测试

```bash
python3 server.py --check
python3 -m unittest
```

[部署与数据说明](deploy/README.md) · [MIT 许可证](LICENSE)

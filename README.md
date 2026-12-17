# holiday-feed

提供中国大陆、台湾、香港、日本和新加坡的公共假期与调休补班日历。按当地自然日计算，可免费读取静态 JSON，无需注册。支持单休与双休，适合按地区、年份下载，也可离线保存完整快照。

[接口文档](API.md) · [清单](https://raw.githubusercontent.com/188edison-a11y/holiday-feed/main/public/v1/manifest.json) · [总表](https://raw.githubusercontent.com/188edison-a11y/holiday-feed/main/public/v1/calendar.json) · [更新记录](https://github.com/188edison-a11y/holiday-feed/actions)

## 快速使用

```sh
base=https://raw.githubusercontent.com/188edison-a11y/holiday-feed/main/public/v1
curl -fsSL "$base/manifest.json"
curl -fsSL "$base/CN/2027/double.json" -o cn-2027.json
```

```js
const url = "https://raw.githubusercontent.com/188edison-a11y/holiday-feed/main/public/v1/CN/2027/double.json";
const response = await fetch(url);
if (!response.ok) throw new Error(String(response.status));
const days = await response.json();
console.log(days.find(day => day.date === "2027-02-14")); // makeup
```

单休仅周日休息，双休周六、周日休息。公告明确的完整放假区间优先。2026 年大陆春节为 2 月 15 至 23 日，2027 年为 2 月 5 至 13 日，两种模式均连休 9 天。2026 年 2 月 14 日是公告补班日，单休按普通工作日计算，双休算额外补班。2027 年 2 月 14 日为周日，两种模式都算额外补班。

## 来源、口径和使用条件

| 地区 | 来源及处理 |
| --- | --- |
| CN | [NateScarlet/holiday-cn](https://github.com/NateScarlet/holiday-cn)，保留 [MIT 许可](LICENSE-NateScarlet.txt)。依据国务院办公厅 [2026 年](https://www.gov.cn/zhengce/zhengceku/202511/content_7047091.htm) 和 [2027 年](https://www.gov.cn/zhengce/zhengceku/202611/content_7085102.htm) 公告处理整段假期和指定上班日。 |
| TW | 行政院人事行政總處[政府行政機關辦公日曆表](https://data.gov.tw/dataset/14718)，经 [ruyut/TaiwanCalendar](https://github.com/ruyut/TaiwanCalendar) 转换，依[政府資料開放授權條款第 1 版](https://data.gov.tw/license)注明来源。按年内办公日历连续休假段处理，排除无标注的普通周末，跨年分段。 |
| HK | 香港特区政府 [1823 公众假期](https://www.1823.gov.hk/tc/hong-kong-public-holidays-ical)，周日依周休处理。遵守[版权声明](https://www.1823.gov.hk/en/copyright-notice)，注意非商业使用条件。 |
| JP | 依据日本内阁府[国民の祝日](https://www8.cao.go.jp/chosei/shukujitsu/gaiyou.html) CSV 加工，含公告休日。见[公共数据使用条款及例外](https://www.cao.go.jp/notice/rule.html)。 |
| SG | 新加坡人力部[公众假期表](https://www.mom.gov.sg/employment-practices/public-holidays)，采用周日为休息日时明确公布的补假。按[网站条款](https://www.mom.gov.sg/terms-of-use)，商业复用网站内容须留意事先书面许可要求。 |

香港、日本和新加坡只采用列明的假期，不扩展相邻周末。实际安排以各地最新公告为准。免费访问不代表所有上游内容均可自由商用。再分发时请保留出处、许可及加工说明。项目代码的许可范围见 [LICENSE](LICENSE)。

## 维护与发布

使用 Python 3.10+ 标准库。Python 无法验证上游证书时会尝试系统 curl 并继续验证证书。请在仓库根目录运行。

```sh
python3 build.py
python3 test.py
python3 verify.py 188edison-a11y/holiday-feed
```

- 构建保留历史年份，每次请求当年及下一年。未公布的下一年暂缺，12 月仍缺会报错。上游失败保留对应旧记录，本地退出码为 2。缺少任一地区当年数据时停止发布。
- GitHub Actions 在北京时间每天 03:17（UTC 19:17）计划运行，可能延迟。首次推送、修改 Python 或工作流也会触发，可在 Actions 中手动运行。每周首次成功核验或数据变化时记录日期，同周内容一致不提交。
- 测试通过后才将 public/v1 下全部产物一次提交到 main。仅数据变更不会触发下一轮。部分来源失败时可发布其余有效结果，工作流最终标红。检查日志和各地区 verifiedOn，核对源格式或公告后修复并重跑。回滚时可暂停工作流，从同一正确提交恢复整个 public/v1，再测试和恢复同步。
- verify.py 针对本地对应版本检查所有公开文件，可用 --ref 指定提交。consumer/pull.py 支持校验、拒绝日期回退和原子替换，当前或未来年份超过 14 天未核验会拒绝安装。
- 独立部署新仓库时先用 GitHub CLI 登录并确认有工作流写入权限，在无 origin 的独立目录运行 `bash publish.sh OWNER/holiday-feed --public`。确保 Actions 可写 main。定期检查[定时任务状态](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)，无需本机常驻进程。

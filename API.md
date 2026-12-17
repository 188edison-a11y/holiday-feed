# holiday-feed 静态 API v1

使用 HTTPS GET，无需令牌。响应为 UTF-8 JSON，Raw 可能返回 text/plain。以清单为准判断覆盖范围，缺失年份表示暂无数据。日历日期使用当地 YYYY-MM-DD 字符串，避免转换为 UTC 时间戳后跨日。

| 资源 | 格式 |
| --- | --- |
| [manifest.json](https://raw.githubusercontent.com/188edison-a11y/holiday-feed/main/public/v1/manifest.json) | schema 为 1。regions 的键为地区，下一层键为年份，值含 source 和 verifiedOn。files 将相对路径映射为原始文件字节的 SHA-256 小写十六进制值，涵盖总表和全部分表，清单自身除外。 |
| [calendar.json](https://raw.githubusercontent.com/188edison-a11y/holiday-feed/main/public/v1/calendar.json) | schema、version、regions。每个地区年份对象含 source、verifiedOn、single 和 double 两个日数组。 |
| [CN/2026/single.json](https://raw.githubusercontent.com/188edison-a11y/holiday-feed/main/public/v1/CN/2026/single.json) | 路径为 `{地区}/{年份}/{模式}.json`，内容与总表对应日数组相同，按升序含全年 365 或 366 条。 |

地区取 CN、TW、HK、JP、SG，模式取 single（周日休息）或 double（周六日休息）。version 和清单顶层 verifiedOn 为各记录中最新的核验日期（北京时间，精度为日），不保证每个来源都在该日成功。日期每周首次核验及内容变化时写入。判断变化应比较哈希。

## 每日字段

| 字段 | 类型与含义 |
| --- | --- |
| date | 当地日期字符串 |
| weekday | 整数，0 为周日，6 为周六 |
| name | 节日或补班说明，无名称为 null |
| type | work 普通工作日、rest 常规休息、holiday 公告假期、makeup 额外补班 |
| isWorkday | 布尔值，work 和 makeup 为 true |
| announcedWork | 布尔值，公告指定上班即为 true |
| extraWork | 布尔值，公告上班且该模式本应休息时为 true |

## 下载与校验

```sh
base=https://raw.githubusercontent.com/188edison-a11y/holiday-feed/main/public/v1
curl -fsSL "$base/calendar.json" -o calendar.json
curl -fsSL "$base/SG/2027/double.json" -o sg.json
python3 consumer/pull.py 188edison-a11y/holiday-feed ./cache/calendar.json
```

浏览器 HTTPS 页面或支持 Web Crypto 的 Node.js 模块可按需读取并校验分表。

```js
const base = "https://raw.githubusercontent.com/188edison-a11y/holiday-feed/main/public/v1/";
async function get(path) {
  const response = await fetch(base + path);
  if (!response.ok) throw new Error(`${path} HTTP ${response.status}`);
  return response;
}
const manifest = await (await get("manifest.json")).json();
const path = "CN/2026/single.json";
if (manifest.schema !== 1 || !manifest.files[path]) throw new Error("不可用");
const bytes = await (await get(path)).arrayBuffer();
const digest = await crypto.subtle.digest("SHA-256", bytes);
const hex = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
if (hex !== manifest.files[path]) throw new Error("校验失败，请稍后重试");
const days = JSON.parse(new TextDecoder().decode(bytes));
console.log(days.find(d => d.date === "2026-02-14"));
```

Raw 缓存可能短暂混用不同提交。哈希不一致时保留上次有效快照，稍后重新请求清单与数据，或把 URL 中的 main 统一替换为同一提交 SHA。建议本地缓存，避免频繁请求。数据使用条件见 [README](README.md)。

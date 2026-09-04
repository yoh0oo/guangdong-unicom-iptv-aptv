# 广东联通 IPTV 源服务

这个项目用于在广东联通宽带/IPTV 环境下获取 IPTV 频道源，生成 APTV 可读取的 M3U 订阅，并通过 HTTP 服务发布。

## 适用范围

本项目当前只针对广东联通 IPTV 接口：

- 频道列表接口默认使用广东联通接口。
- token 鉴权 URL 需要使用你当前广东联通宽带对应的完整 URL。
- batch 播放地址接口默认从 token URL 的协议、IP、端口推导。
- 播放组播源需要内网 UDPXY 服务，例如路由器上的 `udpxy`。

其他地区、其他运营商、非广东联通宽带不能使用这个脚本获取 IPTV 源。

## 功能

- 获取广东联通 IPTV 频道列表。
- 使用完整 token URL 获取访问令牌。
- 批量获取频道播放地址。
- 可同时生成使用 IP 和域名播放地址的 APTV M3U 订阅。
- 将 `udp://`、`rtp://`、`igmp://` 组播地址转换为 UDPXY HTTP 地址，支持 IP 或域名。
- 合并同台标清/高清重复频道，默认优先保留高清。
- 后台定时刷新，默认每 30 分钟刷新一次。

## Docker 部署

复制配置模板：

```bash
cp .env.example .env
```

编辑 `.env`，至少确认这两项：

```bash
IPTV_UDPXY_URL=http://192.168.1.1:9999
IPTV_TOKEN_URL=http://你的广东联通token完整URL
```

创建 `docker-compose.yml`：

```yaml
services:
  iptv-source:
    image: ghcr.io/yoh0oo/guangdong-unicom-iptv-aptv:latest
    container_name: iptv-source
    restart: unless-stopped
    env_file:
      - .env
    ports:
      - "${IPTV_BIND_PORT:-8088}:8088"
    environment:
      IPTV_BIND_HOST: 0.0.0.0
      IPTV_BIND_PORT: 8088
```

启动：

```bash
docker compose up -d
```

查看状态：

```bash
docker compose ps
docker compose logs -f
```

APTV 订阅地址：

```text
http://运行Docker的机器内网IP:8088/iptv.m3u
```

## 配置说明

### UDPXY

如果你的 UDPXY 地址是 `192.168.1.1:9999`：

```bash
IPTV_UDPXY_URL=http://192.168.1.1:9999
```

也可以拆成主机和端口：

```bash
IPTV_UDPXY_HOST=192.168.1.1
IPTV_UDPXY_PORT=9999
```

`IPTV_UDPXY_URL` 优先级更高。

如果只需要一份域名版订阅，可以直接把 UDPXY 域名配置为默认 URL：

```bash
IPTV_UDPXY_URL=https://udpxy.example.com
```

反向代理位于子路径时也可以直接填写：

```bash
IPTV_UDPXY_URL=https://example.com/udpxy
```

生成的频道地址类似：

```text
https://example.com/udpxy/udp/239.1.1.1:1234
```

也可以拆分配置域名、端口和协议：

```bash
IPTV_UDPXY_HOST=udpxy.example.com
IPTV_UDPXY_PORT=443
IPTV_UDPXY_SCHEME=https
```

域名必须指向一个客户端可访问的 UDPXY 服务或反向代理。配置域名只会改变订阅里的播放地址，不会代替 DNS、端口映射或 UDPXY 的部署。

### 同时生成 IP 和域名订阅

分别配置 UDPXY 的 IP 地址和域名地址：

```bash
IPTV_UDPXY_URL=http://192.168.1.1:4022
IPTV_UDPXY_DOMAIN_URL=https://udpxy.example.com
```

服务会用同一份频道缓存同时生成三条订阅地址：

| 订阅路径 | 播放地址类型 | 说明 |
| --- | --- | --- |
| `/iptv.m3u` | IP | 保留的默认兼容入口 |
| `/iptv-ip.m3u` | IP | 明确命名的 IP 版订阅 |
| `/iptv-domain.m3u` | 域名 | 使用 `IPTV_UDPXY_DOMAIN_URL` 的域名版订阅 |

例如：

```text
http://服务器IP:8088/iptv-ip.m3u
https://iptv.example.com/iptv-domain.m3u
```

两份订阅的频道相同，只有频道播放地址的 UDPXY 前缀不同。没有配置 `IPTV_UDPXY_DOMAIN_URL` 时，域名版端点返回 `404`，不会影响原来的订阅。

### 使用域名访问订阅

HTTP 服务本身不限制 `Host`，把域名反向代理到容器的 `8088` 端口后即可使用域名订阅：

```text
https://iptv.example.com/iptv.m3u
```

订阅域名和上面的 UDPXY 播放域名可以相同，也可以不同。如果使用 HTTPS，请在反向代理处配置证书；应用容器仍可保持 HTTP 监听。

### Token URL

每条广东联通宽带的 token 鉴权 URL 可能不同，直接填写完整 URL：

```bash
IPTV_TOKEN_URL=http://你的EPG网关IP:端口/EPG/oauth/v2/token?grant_type=EncryToken...
```

程序会从 `IPTV_TOKEN_URL` 解析出同一个协议、IP 和端口，并自动拼出 batch 接口：

```text
http://你的EPG网关IP:端口/EPG/interEpg/channellist/batch
```

如果你的 batch 路径也不同，再单独配置：

```bash
IPTV_BATCH_URL=http://完整batch接口
```

### 刷新时间

默认每 30 分钟刷新一次：

```bash
IPTV_REFRESH_INTERVAL=1800
```

单位是秒。设置为 `0` 可以关闭后台刷新。

### 同台去重

默认合并同台标清/高清重复频道，并优先保留高清：

```bash
IPTV_DEDUPLICATE_CHANNELS=true
```

如果想保留所有标清和高清频道：

```bash
IPTV_DEDUPLICATE_CHANNELS=false
```

## HTTP 接口

- `GET /health`：服务状态和缓存信息。
- `GET /iptv.m3u`：M3U 播放列表。
- `GET /iptv-ip.m3u`：播放地址使用 `IPTV_UDPXY_URL` 的 IP 版 M3U。
- `GET /iptv-domain.m3u`：播放地址使用 `IPTV_UDPXY_DOMAIN_URL` 的域名版 M3U。
- `GET /iptv.m3u?refresh=1`：强制刷新后返回 M3U。
- `GET /raw.json`：调试用频道 JSON。
- `POST /refresh`：强制刷新缓存。

## 环境变量

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `IPTV_BIND_HOST` | `0.0.0.0` | 服务监听地址 |
| `IPTV_BIND_PORT` | `8088` | 服务监听端口 |
| `IPTV_UDPXY_URL` | 空 | 完整 UDPXY 地址，支持 IP、域名和 HTTPS |
| `IPTV_UDPXY_HOST` | 空 | UDPXY 主机 IP 或域名 |
| `IPTV_UDPXY_PORT` | `4022` | UDPXY 端口 |
| `IPTV_UDPXY_SCHEME` | `http` | 拆分配置时使用的 `http` 或 `https` 协议 |
| `IPTV_UDPXY_DOMAIN_URL` | 空 | 域名版 M3U 使用的完整 UDPXY URL |
| `IPTV_TOKEN_URL` | 必填 | 广东联通宽带对应的完整 token URL |
| `IPTV_BATCH_URL` | 空 | 完整 batch 接口；默认从 `IPTV_TOKEN_URL` 推导 |
| `IPTV_ALL_CHANNELS_URL` | 广东联通内置接口 | 频道列表接口 |
| `IPTV_CACHE_TTL` | `1800` | 请求时缓存过期秒数 |
| `IPTV_REFRESH_INTERVAL` | `1800` | 后台刷新间隔秒数 |
| `IPTV_DEDUPLICATE_CHANNELS` | `true` | 是否合并同台重复频道 |
| `IPTV_REQUEST_TIMEOUT` | `10` | 请求超时秒数 |

## 本机运行

不使用 Docker 时：

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

export IPTV_UDPXY_URL=http://192.168.1.1:9999
export IPTV_TOKEN_URL='http://你的广东联通token完整URL'
python3 iptv.py serve --host 0.0.0.0 --port 8088
```

单次生成 M3U：

```bash
python3 iptv.py once --format m3u > iptv.m3u
```

分别生成 IP 版和域名版文件：

```bash
python3 iptv.py once --format m3u --variant ip > iptv-ip.m3u
python3 iptv.py once --format m3u --variant domain > iptv-domain.m3u
```

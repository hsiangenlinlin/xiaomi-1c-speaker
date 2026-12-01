# Xiaomi 1C Speaker for Home Assistant

[English](README.md) | 繁體中文

讓已刷入 Valetudo 的小米 1C 變成 Home Assistant（HA）的媒體播放器。你可以在 HA 的「媒體」選一段音檔，也可以讓自動化透過掃地機播報台灣中文。只需要喇叭時，單獨安裝這個整合即可。

## 在我的 Home Assistant 安裝

<!-- ha-marketplace:exclude-start -->
[![在我的 Home Assistant 開啟 Xiaomi 1C Speaker 安裝頁](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=hsiangenlinlin&repository=xiaomi-1c-speaker&category=integration)
<!-- ha-marketplace:exclude-end -->

1. 用 HA 管理員帳號開啟按鈕。第一次使用 My Home Assistant 時，填入**你自己的 HA 網址**。HA 2026.11 起會開啟內建的 **Marketplace**；較早版本需先有 [HACS](https://www.hacs.xyz/docs/use/)。
2. 確認專案是 `hsiangenlinlin/xiaomi-1c-speaker`。若畫面詢問，依提示連結 GitHub、加入自訂儲存庫，在 **Xiaomi 1C Speaker** 頁按「安裝」（舊版 HACS 顯示「下載」）。
3. 依下節準備 SSH 私鑰，再於設定表單填入掃地機 IPv4 和金鑰路徑。安裝後通常會直接開啟表單。若系統提示重新啟動，先重啟 HA Core。稍後也可從這裡回到表單。[在我的 HA 新增 Xiaomi 1C Speaker](https://my.home-assistant.io/redirect/config_flow_start/?domain=xiaomi_1c_speaker)

## 安裝前確認

| 項目 | 需要的條件 |
| --- | --- |
| 掃地機 | 研究使用的小米 1C 型號為 `STYTJ01ZHM`，內部型號 `dreame.vacuum.mc1808`。整合會核對平台 `p1904`、ARMv7、原廠韌體 `4.3.3_1122`，以及原廠播放程式和提示音腳本的雜湊。相同商品名可能搭載不同主板。 |
| 區域網路 | HA Core 能從可信任的區網以 SSH 登入掃地機，也能透過 HTTP 存取 Valetudo 的喇叭音量 API。準備好掃地機的 IPv4 位址。 |
| SSH | 你已有可用於登入這台掃地機的 `root` SSH 私鑰。第一次新增整合時，請先核對位址確實屬於自己的掃地機。整合會記住首次連線取得的伺服器公鑰，往後連線都會比對。 |
| Home Assistant | HA Core 的執行環境中有 `ffmpeg` 與 `ffprobe`，並支援 Vorbis 編碼。需要台灣中文播報時，再準備能獨立產生語音的 Edge TTS 整合。 |

### 準備 SSH 私鑰

用你平常管理 HA 設定檔的私有檔案傳輸方式，把已能登入自己掃地機的 SSH 私鑰副本放在 HA。表單預設讀取 `/config/xiaomi_1c_speaker/robot.id_rsa`。私鑰目錄設為 `0700`，檔案設為 `0600`，且執行 HA Core 的帳號可讀。若放在其他位置，填入 HA Core 可讀的絕對路徑。避開 `www/`、`media/` 和 Git。

## 手動 ZIP 安裝

1. 下載本專案的 ZIP 並在電腦解壓縮。打開其中的 `custom_components`，只將整個 `xiaomi_1c_speaker` 子目錄複製到 HA 設定目錄下的 `custom_components/`。若該目錄尚不存在，先建立它。HA OS 上完成後應該找得到 `/config/custom_components/xiaomi_1c_speaker/manifest.json`。
2. 備妥上節的 SSH 私鑰，重新啟動 **Home Assistant Core**。
3. 使用上方的「在我的 HA 新增 Xiaomi 1C Speaker」連結，或到「設定 → 裝置與服務 → 新增整合」搜尋 **Xiaomi 1C Speaker**，再填入掃地機 IPv4 和私鑰路徑。

## 第一次播放

先記下原本音量，再用播放器的音量滑桿調至約 20%。這個音量也會套用到原廠提示音。將一段短音檔命名為 `example.mp3`，放進 HA「媒體 → 我的媒體」的最上層。從該頁選擇 Xiaomi 1C Speaker 後播放，或在「開發者工具 → 動作」切換至 YAML 並執行以下內容。如果 HA 分配了其他實體 ID，將範例換成你的 ID。

```yaml
action: media_player.play_media
target:
  entity_id: media_player.xiaomi_1c_speaker
data:
  media_content_id: media-source://media_source/local/example.mp3
  media_content_type: music
```

每次播放時，HA 會先下載音檔、轉為 Ogg Vorbis，再透過 SSH 把隨附的 `runner.sh` 和音檔送到掃地機的 RAM 暫存目錄，由機器內建的 `ogg123` 播放。正常時會先緩衝，再進入播放，播完後回到閒置。可按停止或使用 `media_player.media_stop`。測試結束後可把音量調回原值。

### 台灣中文 TTS

已設定 Edge TTS 的話，可在相同的動作頁執行下例。請把 `tts.edge_tts` 換成自己的 Edge TTS 實體 ID。這個動作會取代正在播放的音檔。

```yaml
action: tts.speak
target:
  entity_id: tts.edge_tts
data:
  media_player_entity_id: media_player.xiaomi_1c_speaker
  message: "洗衣機已經洗好了。"
  language: zh-TW
  options:
    voice: zh-TW-HsiaoChenNeural
```

## 播放限制與排錯

支援 HA 媒體庫和 HA 可直接下載的 HTTP／HTTPS 音檔。每次播放的上限為下載 128 MiB、轉檔後 32 MiB、長度 1 小時。播放器一次播放一個檔案，收到下一首時會取代上一首。需要登入的媒體頁、DRM、無限網路電台、佇列、暫停續播及跳轉都超出目前支援範圍。

| 現象 | 可以怎麼確認 |
| --- | --- |
| 搜尋不到整合 | 檢查上方 `manifest.json` 的最終路徑。留意 ZIP 解壓後是否多複製了一層資料夾。確認已重啟 HA Core，並在 HA 系統日誌查看整合載入或相依套件錯誤。 |
| 無法完成新增 | 確認 IPv4 屬於這台掃地機、HA Core 可達 SSH、私鑰路徑與權限正確。機型、韌體或原廠音訊檔案不符也會拒絕連線。 |
| 實體無法使用或不能調音量 | 確認 HA Core 到 Valetudo 的 HTTP 連線及喇叭音量 API 可用。用 HA Core 連到的位址測試。 |
| 音檔播不出來 | 在「開發者工具 → 狀態」找播放器，檢查 `last_error` 與 `playback_result`。先試短的本機 MP3，檢查 FFmpeg、FFprobe、檔案大小及媒體位置。若只有 TTS 失敗，再單獨驗證 TTS 實體能產生音訊。 |
| 遇到原廠提示音時停止 | 原廠提示音優先。開始前若音訊忙碌，播放器最多等 60 秒。播放途中被提示音打斷會回報 `interrupted`，之後可手動重播。 |

## 移除

先停止播放，若曾調整音量則恢復原值。在「設定 → 裝置與服務」移除 Xiaomi 1C Speaker 的設定項目，再回到 Marketplace 或 HACS 解除安裝。若是手動安裝，移除 HA 上的 `custom_components/xiaomi_1c_speaker` 並重啟 HA Core。確認其他服務沒有共用這份私鑰，再移除專為此整合建立的副本。掃地機的專用暫存位於 RAM，會在掃地機下次重開時清除。

## 驗證範圍

- 一台 Xiaomi 1C（mc1808、原廠韌體 `4.3.3_1122`）搭配 HA Core `2026.7.4`。透過 HA 播放狀態與機器上的音訊程序確認 WAV、MP3、M4A、FLAC、Ogg、HTTP 音檔及台灣中文 Edge TTS 播放流程。
- 已驗證原廠提示音插播、緩衝或播放中停止，以及無效檔案的錯誤回報。
- 16 項本機自動測試通過。

### 從原始碼執行測試

在有 Python 3.11 以上、`ffmpeg` 與 `ffprobe` 的開發機上，於原始碼目錄執行以下指令。測試會在本機回環位址提供合成音檔，不需掃地機或 HA 帳號。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install aiohttp asyncssh==2.21.1 pytest pytest-asyncio
.venv/bin/python -m pytest -q tests
```

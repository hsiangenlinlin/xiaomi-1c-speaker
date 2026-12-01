# Xiaomi 1C Speaker for Home Assistant

English | [繁體中文](README.zh-TW.md)

Play Home Assistant media and text-to-speech announcements through the speaker on a rooted Xiaomi 1C. You can install this integration independently of the camera app.

## Install in Home Assistant

[![Open Xiaomi 1C Speaker in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=hsiangenlinlin&repository=xiaomi-1c-speaker&category=integration)

Open the button as a Home Assistant administrator. Enter your own HA address if prompted. Home Assistant 2026.11 and later opens Marketplace. Earlier versions require [HACS](https://www.hacs.xyz/docs/use/). Confirm the repository, connect GitHub if prompted, and select **Install** (or **Download** in HACS). Restart HA Core if requested.

### Before setup

- Use a Xiaomi 1C with internal model `dreame.vacuum.mc1808`, platform `p1904`, ARMv7 and firmware `4.3.3_1122`. Setup checks the firmware and the original audio tools.
- HA Core needs SSH access to the robot, HTTP access to its Valetudo volume API, and `ffmpeg` and `ffprobe` with Vorbis encoding available in its environment.
- Copy your existing robot root SSH key into HA's private configuration directory. The default is `/config/xiaomi_1c_speaker/robot.id_rsa`. Give the directory mode `0700` and the file mode `0600`, with HA Core able to read it. Keep the key outside Git, `www/` and `media/`.

Verify the robot's IPv4 address on your trusted LAN before the first connection. Setup saves its host key for subsequent checks. Enter the IPv4 address and the absolute key path in the setup form. To reopen it, go to **Settings → Devices & services → Add integration → Xiaomi 1C Speaker**. [Open the setup form](https://my.home-assistant.io/redirect/config_flow_start/?domain=xiaomi_1c_speaker)

### Manual ZIP installation

Download the release ZIP and copy its `custom_components/xiaomi_1c_speaker` folder into your HA configuration directory. On HAOS the manifest should be at `/config/custom_components/xiaomi_1c_speaker/manifest.json`. Restart HA Core and open the setup form above. [Download the install ZIP](https://github.com/hsiangenlinlin/xiaomi-1c-speaker/releases/download/v0.1.1/xiaomi-1c-speaker-0.1.1.zip)

## Play a short audio clip

Note the current volume and start at about 20%. Volume is shared with the robot's own prompts. Upload a short MP3 named `example.mp3` to **Media → My media**, select the speaker, and play it. Alternatively, paste this into **Developer tools → Actions**. Use your assigned player entity ID in both examples.

```yaml
action: media_player.play_media
target:
  entity_id: media_player.xiaomi_1c_speaker
data:
  media_content_id: media-source://media_source/local/example.mp3
  media_content_type: music
```

For each playback, HA downloads the audio, converts it to Ogg Vorbis, and sends the bundled `runner.sh` and audio over SSH to `/tmp/codex_audio/` in the robot's RAM. The script starts the built-in `ogg123` player. The next playback prepares these files again after a reboot. Use **Stop** or `media_player.media_stop` to end playback.

### Taiwanese Mandarin text-to-speech

Configure Edge TTS first and substitute your own TTS entity below. A new announcement replaces any current clip.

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

## Limits and troubleshooting

HA media sources and directly downloadable HTTP/HTTPS audio are supported. Each clip is limited to a 128 MiB download, 32 MiB after conversion, and one hour. Playback handles one clip at a time. DRM, login pages, continuous radio, queuing, pause/resume and seeking are unsupported.

| Symptom | What to check |
|---|---|
| Integration missing | Check the manifest path, restart HA Core after manual installation, and inspect the HA system log for dependency errors. |
| Setup fails | Check the robot address, SSH access, key permissions, firmware and original audio tools. |
| Entity unavailable or volume fails | Check that HA Core can reach the Valetudo volume API. |
| Clip fails | Inspect the entity's `last_error` and `playback_result`. Try a short local MP3 and verify FFmpeg, FFprobe and the media path. If only TTS fails, check the TTS provider. |
| A robot prompt interrupts playback | The player waits up to 60 seconds for an existing prompt. A prompt during playback takes priority and the result becomes `interrupted`. Replay the clip when ready. |

## Uninstall

Stop playback and restore the previous volume. Remove the integration entry under **Settings → Devices & services**, then uninstall it through Marketplace or HACS. For a manual install, remove the component folder and restart HA Core. Remove the dedicated key copy only if no other service uses it. The robot's temporary files clear on reboot.

## Validation

Playback was verified through HA state and robot audio processes on one mc1808 running firmware `4.3.3_1122` with HA Core `2026.7.4`. Tests covered WAV, MP3, M4A, FLAC, Ogg, HTTP audio, Taiwanese Mandarin Edge TTS, factory prompt interruptions, stopping during buffering and playback, and invalid-file reporting. All 16 local tests passed.

To run the tests from the source directory, use Python 3.11 or later with FFmpeg and FFprobe. The tests serve synthetic audio over loopback.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install aiohttp asyncssh==2.21.1 pytest pytest-asyncio
.venv/bin/python -m pytest -q tests
```

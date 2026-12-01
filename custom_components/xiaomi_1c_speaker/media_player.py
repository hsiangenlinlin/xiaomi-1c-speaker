"""Home Assistant media source/URL audio player for rooted Xiaomi 1C."""
from datetime import timedelta
import asyncio
import aiohttp
from homeassistant.components import media_source
from homeassistant.components.media_player import MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState
from homeassistant.components.media_player.browse_media import async_process_play_media_url
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
from .backend import Playback, AudioError

SCAN_INTERVAL = timedelta(seconds=15)

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Speaker(hass, entry)], True)

class Speaker(MediaPlayerEntity):
    _attr_name = 'Xiaomi 1C Speaker'
    _attr_icon = 'mdi:robot-vacuum'
    _attr_state = MediaPlayerState.IDLE
    _attr_supported_features = (MediaPlayerEntityFeature.PLAY_MEDIA | MediaPlayerEntityFeature.STOP |
                                MediaPlayerEntityFeature.VOLUME_SET | MediaPlayerEntityFeature.VOLUME_MUTE |
                                MediaPlayerEntityFeature.BROWSE_MEDIA)

    def __init__(self, hass, entry):
        self.hass = hass
        self._attr_unique_id = f'{entry.data["host"]}_speaker'
        self._attr_device_info = {'identifiers': {('xiaomi_1c_speaker', entry.data['host'])},
                                 'name': 'Xiaomi 1C Speaker', 'manufacturer': 'Dreame / Xiaomi',
                                 'model': '1C (mc1808)', 'configuration_url': f'http://{entry.data["host"]}/'}
        self.session = async_get_clientsession(hass)
        self.base = f'http://{entry.data["host"]}/api/v2/robot/capabilities/SpeakerVolumeControlCapability'
        self.player = Playback(dict(entry.data), self.session, self._event)
        self._last_result = 'idle'
        self._last_error = None
        self._unmute_volume = .5
        self._removed = False

    @property
    def extra_state_attributes(self):
        return {'playback_result': self._last_result, 'last_error': self._last_error,
                'system_sound_policy': 'system_priority_interrupt',
                'max_duration_seconds': 3600, 'max_input_megabytes': 128}

    def _event(self, kind, value):
        if self._removed: return
        self._last_result = kind
        self._last_error = value if kind == 'error' else {'connection_lost': 'Robot playback lease expired', 'busy': 'System audio remained busy for 60 seconds', 'failed': 'Robot audio playback failed'}.get(kind)
        if kind == 'playing':
            self._attr_state = MediaPlayerState.PLAYING
            self._attr_media_duration = value
            self._attr_media_position = 0
            self._attr_media_position_updated_at = dt_util.utcnow()
        elif kind == 'buffering':
            self._attr_state = MediaPlayerState.BUFFERING
            self._attr_media_duration = None
            self._attr_media_position = None
        else:
            self._attr_state = MediaPlayerState.IDLE
            self._attr_media_position = None
        self.async_write_ha_state()

    async def async_update(self):
        try:
            async with self.session.get(self.base, timeout=aiohttp.ClientTimeout(total=8)) as r:
                r.raise_for_status()
                volume = float((await r.json())['volume']) / 100
            self._attr_volume_level = volume
            self._attr_is_volume_muted = volume == 0
            self._attr_available = True
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError):
            self._attr_available = False

    async def async_set_volume_level(self, volume):
        if not 0 <= volume <= 1: raise HomeAssistantError('Volume must be between 0 and 1')
        try:
            async with self.session.put(self.base, json={'action': 'set_volume', 'value': round(volume * 100)},
                                        timeout=aiohttp.ClientTimeout(total=8)) as r:
                r.raise_for_status()
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise HomeAssistantError('Unable to set robot volume') from None
        self._attr_volume_level = volume
        self._attr_is_volume_muted = volume == 0
        self.async_write_ha_state()

    async def async_mute_volume(self, mute):
        if mute and self.volume_level:
            self._unmute_volume = self.volume_level
        await self.async_set_volume_level(0 if mute else self._unmute_volume)

    async def async_play_media(self, media_type, media_id, **kwargs):
        enqueue = kwargs.get('enqueue')
        if enqueue not in (None, 'replace'):
            raise HomeAssistantError('Queueing is not supported')
        # HA tts.speak passes announce=True even without MEDIA_ANNOUNCE support.
        # We accept it as replacement playback; do not advertise automatic resume.
        try:
            if media_source.is_media_source_id(media_id):
                resolved = await media_source.async_resolve_media(self.hass, media_id, self.entity_id)
                media_id = resolved.url
            url = async_process_play_media_url(self.hass, media_id)
            self._attr_media_title = str(kwargs.get('extra', {}).get('title') or 'Audio')[:160]
            await self.player.play(url)
        except AudioError as exc:
            raise HomeAssistantError(str(exc)) from None

    async def async_media_stop(self):
        await self.player.stop()

    async def async_browse_media(self, media_content_type=None, media_content_id=None):
        return await media_source.async_browse_media(
            self.hass, media_content_id,
            content_filter=lambda item: item.media_content_type.startswith('audio/'))

    async def async_will_remove_from_hass(self):
        await self.player.stop()
        self._removed = True
        await super().async_will_remove_from_hass()

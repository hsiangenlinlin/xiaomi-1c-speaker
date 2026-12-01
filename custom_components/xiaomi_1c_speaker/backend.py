"""Controls robot speaker and dedicated RAM files. Never runs vendor test scripts.
FFmpeg processes only a bounded downloaded file on HA; firmware files are read-only.
"""
import asyncio
import ipaddress
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlsplit
import uuid

import aiohttp
import asyncssh

ROOT = '/tmp/codex_audio'
MAX_INPUT = 128 * 1024 * 1024
MAX_OUTPUT = 32 * 1024 * 1024
MAX_SECONDS = 3600
EXPECTED = {
    '/usr/bin/ogg123': 'af4fa0cc390dc770b01aed3123b8e2c35b466e6972c2cf262b8642a4752397a4',
    '/ava/script/mediad_script.sh': '4c626402f372fc276f262b9db779c75d616ff5f943998561bbb3a18cac529701',
}

class AudioError(Exception):
    """Safe error message without URLs, keys, or device identifiers."""


def validate_host(host):
    return str(ipaddress.IPv4Address(host))


def validate_url(url):
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
        raise AudioError('Only HTTP/HTTPS media URLs without embedded credentials are supported')
    return url


async def connect(data):
    host = validate_host(data['host'])
    key = data.get('host_key')
    known = (host + ' ' + key).encode() if key else None
    return await asyncssh.connect(host, username='root', client_keys=[data['key_path']],
                                  known_hosts=known, connect_timeout=8, login_timeout=8,
                                  keepalive_interval=5, keepalive_count_max=2)


async def verify(conn):
    result = await conn.run('cat /etc/os-release; uname -m; sha256sum /usr/bin/ogg123 /ava/script/mediad_script.sh', check=True, timeout=10)
    text = result.stdout
    if '"p1904"' not in text or 'armv7l' not in text or '4.3.3_1122' not in text:
        raise AudioError('Robot model or firmware not supported')
    for path, digest in EXPECTED.items():
        if f'{digest}  {path}' not in text:
            raise AudioError('Robot audio software changed; compatibility check required')


async def run_process(*args, timeout=180):
    proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE,
                                               stderr=asyncio.subprocess.DEVNULL)
    try:
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout)
        if proc.returncode:
            raise AudioError('Audio decoding or conversion failed')
        return stdout
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


async def encoder_options(ffmpeg):
    encoders = (await run_process(ffmpeg, '-v', 'error', '-encoders', timeout=15)).decode()
    if 'libvorbis' in encoders:
        return ['-ac', '1', '-c:a', 'libvorbis']
    # Native FFmpeg Vorbis encoder requires stereo; robot ogg123 decodes both.
    if 'vorbis' in encoders:
        return ['-ac', '2', '-c:a', 'vorbis', '-strict', 'experimental']
    raise AudioError('FFmpeg has no Ogg Vorbis encoder')


async def convert(session, url, directory):
    validate_url(url)
    ffmpeg, ffprobe = shutil.which('ffmpeg'), shutil.which('ffprobe')
    if not ffmpeg or not ffprobe:
        raise AudioError('FFmpeg and FFprobe are required on Home Assistant')
    source, output = Path(directory) / 'input', Path(directory) / 'output.ogg'
    size = 0
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=180), max_redirects=5) as response:
            response.raise_for_status()
            if response.content_length and response.content_length > MAX_INPUT:
                raise AudioError('Audio file exceeds 128 MiB')
            with source.open('wb') as file:
                async for chunk in response.content.iter_chunked(65536):
                    size += len(chunk)
                    if size > MAX_INPUT:
                        raise AudioError('Audio file exceeds 128 MiB')
                    file.write(chunk)
        # No network protocols allowed inside a playlist or media container.
        await run_process(ffmpeg, '-nostdin', '-v', 'error', '-protocol_whitelist', 'file,pipe',
                          '-i', str(source), '-map', '0:a:0', '-vn', '-map_metadata', '-1',
                          *(await encoder_options(ffmpeg)), '-ar', '24000', '-b:a', '48k',
                          '-t', str(MAX_SECONDS + 1), '-fs', str(MAX_OUTPUT), '-y', str(output))
        meta = json.loads(await run_process(ffprobe, '-v', 'error', '-show_entries',
                                           'format=duration', '-of', 'json', str(output), timeout=15))
        duration = float(meta['format']['duration'])
        if duration <= 0 or duration > MAX_SECONDS or output.stat().st_size >= MAX_OUTPUT - 65536:
            raise AudioError('Audio exceeds one hour or the 32 MiB converted-file limit')
        return output, duration
    except asyncio.CancelledError:
        raise
    except AudioError:
        raise
    except Exception:
        raise AudioError('Unable to download or decode the audio file') from None


class Playback:
    def __init__(self, data, session, event):
        self.data, self.session, self.event = data, session, event
        self.task = None
        self.job = None
        self.conn = None
        self.lock = asyncio.Lock()

    async def play(self, url):
        validate_url(url)
        async with self.lock:
            await self._stop()
            self.job = uuid.uuid4().hex
            self.event('buffering', None)
            self.task = asyncio.create_task(self._play(url, self.job))

    async def stop(self):
        async with self.lock:
            await self._stop()
            self.event('stopped', None)

    async def _stop(self):
        if self.task:
            # Cancel preparation too. _play's finally stops only this UUID's process.
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None

    async def _play(self, url, job):
        conn = None
        process = None
        heartbeat = None
        try:
            with tempfile.TemporaryDirectory(prefix='xiaomi1c-audio-') as directory:
                output, duration = await convert(self.session, url, directory)
                conn = await connect(self.data)
                self.conn = conn
                await verify(conn)
                prep = await conn.run(
                    f'test ! -L {ROOT} && mkdir -p {ROOT} && chmod 700 {ROOT} && '
                    f'test ! -L {ROOT}/runner.sh && cat > {ROOT}/runner.sh',
                    input=await asyncio.to_thread(Path(__file__).with_name('runner.sh').read_text),
                    timeout=10)
                if prep.exit_status:
                    raise AudioError('Cannot prepare robot audio directory')
                # Fixed UUID filename; no user URL/name ever becomes a shell command.
                upload = await conn.run(f'cat > {ROOT}/{job}.ogg',
                                        input=await asyncio.to_thread(output.read_bytes),
                                        encoding=None, timeout=30)
                if upload.exit_status:
                    raise AudioError('Audio upload failed')
                await conn.run(f'sh {ROOT}/runner.sh lease {job}', check=True, timeout=8)
                async def renew():
                    try:
                        while True:
                            await asyncio.sleep(3)
                            await conn.run(f'sh {ROOT}/runner.sh lease {job}', check=True, timeout=8)
                    except Exception:
                        pass  # Robot-side 12-second lease stops even when SSH is gone.
                heartbeat = asyncio.create_task(renew())
                process = await conn.create_process(f'sh {ROOT}/runner.sh run {job}')
                terminal = False
                async with asyncio.timeout(duration + 90):
                    async for line in process.stdout:
                        state = line.strip()
                        if state == 'PLAYING': self.event('playing', duration)
                        elif state in ('FINISHED', 'INTERRUPTED', 'STOPPED', 'BUSY', 'FAILED', 'CONNECTION_LOST'):
                            terminal = True
                            self.event(state.lower(), None)
                    await process.wait()
                if not terminal:
                    raise AudioError('Robot playback ended without a completion status')
        except asyncio.CancelledError:
            raise
        except AudioError as exc:
            self.event('error', str(exc))
        except Exception:
            self.event('error', 'Robot connection or playback failed')
        finally:
            if heartbeat:
                heartbeat.cancel()
                await asyncio.gather(heartbeat, return_exceptions=True)
            if conn:
                try:
                    await conn.run(f'sh {ROOT}/runner.sh stop {job}', timeout=8)
                    # Wait for the waiting/playing runner to observe cancellation before deleting it.
                    if process:
                        await asyncio.wait_for(process.wait_closed(), 5)
                    await conn.run(f'rm -f {ROOT}/{job}.ogg {ROOT}/{job}.cancel {ROOT}/{job}.lease {ROOT}/{job}.lease.new', timeout=8)
                except Exception:
                    pass
                conn.close()
                await conn.wait_closed()
            self.conn = None

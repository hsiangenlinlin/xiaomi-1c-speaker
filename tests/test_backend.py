import asyncio
import importlib.util
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import AsyncMock
import aiohttp
from aiohttp import web
import pytest

spec=importlib.util.spec_from_file_location('speaker_backend',Path(__file__).parents[1]/'custom_components/xiaomi_1c_speaker/backend.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)

@pytest.mark.parametrize('url',['file:///etc/passwd','ftp://host/a','http://user:password@host/a','javascript:alert(1)','/relative'])
def test_reject_urls(url):
    with pytest.raises(b.AudioError): b.validate_url(url)

def test_reject_shell_host():
    with pytest.raises(ValueError): b.validate_host('192.0.2.1; reboot')

@pytest.mark.asyncio
async def test_pinned_software():
    conn=AsyncMock()
    conn.run.return_value.stdout='"p1904" armv7l 4.3.3_1122 wronghash'
    with pytest.raises(b.AudioError): await b.verify(conn)

@pytest.mark.asyncio
async def test_stop_cancels_download_and_replacement(monkeypatch):
    entered=asyncio.Event();cancelled=[]
    async def downloading(session,url,directory):
        entered.set()
        try: await asyncio.Event().wait()
        finally: cancelled.append(url)
    monkeypatch.setattr(b,'convert',downloading)
    events=[];player=b.Playback({},None,lambda *event:events.append(event))
    await player.play('http://example.test/first')
    await entered.wait();entered.clear()
    await player.play('http://example.test/second')
    await entered.wait()
    await player.stop()
    assert cancelled==['http://example.test/first','http://example.test/second']
    assert events[-1][0]=='stopped'

@pytest.mark.asyncio
async def test_actual_transcode_and_invalid_file(tmp_path):
    wav=tmp_path/'test.wav'
    await b.run_process('ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=0.5','-y',str(wav))
    app=web.Application()
    app.router.add_get('/good',lambda request:web.Response(body=wav.read_bytes()))
    app.router.add_get('/bad',lambda request:web.Response(body=b'not audio'))
    app.router.add_get('/large',lambda request:web.Response(headers={'Content-Length':str(b.MAX_INPUT+1)}))
    runner=web.AppRunner(app);await runner.setup()
    site=web.TCPSite(runner,'127.0.0.1',0);await site.start()
    port=site._server.sockets[0].getsockname()[1]
    try:
        async with aiohttp.ClientSession() as session:
            with tempfile.TemporaryDirectory() as directory:
                output,duration=await b.convert(session,f'http://127.0.0.1:{port}/good',directory)
                assert output.read_bytes().startswith(b'OggS') and .4<duration<1
            for path in ['bad','large']:
                with tempfile.TemporaryDirectory() as directory:
                    with pytest.raises(b.AudioError):await b.convert(session,f'http://127.0.0.1:{port}/{path}',directory)
    finally:await runner.cleanup()

@pytest.mark.asyncio
async def test_converter_cancellation_reaps_process():
    task=asyncio.create_task(b.run_process('sleep','60'))
    await asyncio.sleep(.1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):await task

@pytest.mark.parametrize('job',['../file','a;echo bad','a'*31,'a'*33,'g'*32])
def test_runner_rejects_untrusted_job(job):
    path=Path(b.__file__).with_name('runner.sh')
    assert subprocess.run(['sh',str(path),'stop',job],capture_output=True).returncode==64


@pytest.mark.asyncio
async def test_ha_tts_announce_is_accepted_but_queue_is_not():
    # Execute the actual entity method without requiring a full HA installation.
    import ast
    from types import SimpleNamespace
    tree=ast.parse(Path(b.__file__).with_name('media_player.py').read_text())
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Speaker')
    method=next(n for n in cls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='async_play_media')
    namespace={'HomeAssistantError':RuntimeError,'AudioError':b.AudioError,
               'media_source':SimpleNamespace(is_media_source_id=lambda url:False),
               'async_process_play_media_url':lambda hass,url:url}
    exec(compile(ast.Module(body=[method],type_ignores=[]),'entity_method','exec'),namespace)
    entity=SimpleNamespace(hass=None,player=SimpleNamespace(play=AsyncMock()))
    await namespace['async_play_media'](entity,'music','http://ha/audio.mp3',announce=True)
    entity.player.play.assert_awaited_once_with('http://ha/audio.mp3')
    with pytest.raises(RuntimeError):
        await namespace['async_play_media'](entity,'music','http://ha/audio.mp3',enqueue='add')

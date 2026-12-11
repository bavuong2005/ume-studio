"""Phase 2 browser fixture: real API, isolated config, fake external effects."""
from dataclasses import replace
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import backend_adapter as ba
from server import create_app
sandbox=tempfile.TemporaryDirectory()
root=Path(sandbox.name)
ba.ROOT=root
ap=root/'audience.json';tp=root/'twitch.json'
ba.ac.save_config(ba.ac.AudienceConfig(),ap)
ba.tc.save_config(ba.tc.BotConfig(channel='testchannel'),tp)
aload,asave=ba.ac.load_config,ba.ac.save_config
tload,tsave=ba.tc.load_config,ba.tc.save_config
ba.ac.load_config=lambda: aload(ap)
ba.ac.save_config=lambda c: asave(c,ap)
ba.tc.load_config=lambda: tload(tp)
ba.tc.save_config=lambda c: tsave(c,tp)
state={'running':False,'state':'stopped','messages_session':0,'max_messages_per_session':60,'max_duration_minutes':90}
ba.audience.snapshot=lambda: dict(state)
ba.audience.is_running=lambda: state['running']
ba.audience.read_feed=lambda: [{'sender_name':'Test Viewer','content':'Tin nhắn local thử nghiệm <script>unsafe</script>'}]
def start(**kwargs):
    state.update(running=True,state='running')
    return 'started'
def control(name):
    state['state']=name
    if name=='stopped':state['running']=False
    return name
ba.audience.start_worker=start
ba.audience.pause_worker=lambda:control('paused')
ba.audience.resume_worker=lambda:control('running')
ba.audience.stop_worker=lambda:control('stopped')
ba.audience.submit_cue=lambda text:'queued: '+text
ba.twitch.snapshot=lambda: {'running':False,'phase':'stopped','dry_run':True}
ba.twitch.is_running=lambda:False
ba.twitch.start_worker=lambda:'started'
ba.twitch.stop_worker=lambda:'stopped'
class FakeLLM:
    client=Mock()
    def check_server_health(self):return True,'GPU fixture ready'
    def stream_chat_completion(self,*args,**kwargs):
        for text in ['Xin chào.\n','```python\n','print("hello")\n','```\n','**Hoàn tất**']:
            time.sleep(.25)
            yield text
ba.ModalLLMClient=FakeLLM
backend=ba.Backend()
app=create_app(backend)

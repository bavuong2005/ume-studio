"""Phase 1 offline gate: fake network/worker boundaries, temporary configs."""
from dataclasses import asdict, replace
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from fastapi.testclient import TestClient
import backend_adapter as ba
from server import create_app

class Gate(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.backend = ba.Backend()
        self.patches = [patch.object(ba, 'ROOT', self.root),
                        patch.object(httpx.Client, 'send', side_effect=AssertionError('remote HTTP forbidden')),
                        patch.object(ba, 'ModalLLMClient', side_effect=AssertionError('GPU forbidden'))]
        # TestClient also uses httpx.send, so prohibit the underlying network transport instead.
        self.patches[1] = patch.object(httpx.HTTPTransport, 'handle_request', side_effect=AssertionError('network forbidden'))
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.client = TestClient(create_app(self.backend))
        self.addCleanup(self.client.close)

    def test_status_local_only_and_sessions_isolated(self):
        with patch.object(ba.ac, 'load_config', return_value=ba.ac.AudienceConfig()), \
             patch.object(ba.tc, 'load_config', return_value=ba.tc.BotConfig()), \
             patch.object(ba.audience, 'snapshot', return_value={'running': False}), \
             patch.object(ba.audience, 'read_feed', return_value=[]), \
             patch.object(ba.twitch, 'snapshot', return_value={'running': False}):
            for url in ['/api/gpu/status', '/api/va/state', '/api/twitch/state']:
                r = self.client.get(url)
                self.assertEqual(r.status_code, 200, r.text)
                self.assertIsInstance(r.json(), dict)
                self.assertNotIn('access_token', r.text)
            self.assertEqual(self.client.get('/api/gpu/status').json()['status'], 'unknown')
        first = self.client.get('/api/chat/sessions').json()['active_id']
        self.assertEqual(first, self.client.get('/api/chat/sessions').json()['active_id'])
        with TestClient(create_app(self.backend)) as other:
            self.assertNotEqual(first, other.get('/api/chat/sessions').json()['active_id'])

    def test_sse_success_error_and_validation(self):
        closed = threading.Event()
        def tokens(*args, **kwargs):
            try:
                yield 'Xin '
                yield 'chào'
            finally:
                closed.set()
        fake = Mock()
        fake.stream_chat_completion.side_effect = tokens
        with patch.object(ba, 'ModalLLMClient', return_value=fake):
            r = self.client.post('/api/chat/stream', json={'message': 'Hello'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('text/event-stream', r.headers['content-type'])
        for event in ['start', 'token', 'done']:
            self.assertIn('event: '+event, r.text)
        self.assertTrue(closed.wait(2))
        state = self.client.get('/api/chat/sessions').json()['sessions'][0]
        self.assertEqual(state['messages'][-1]['content'], 'Xin chào')
        self.assertFalse(fake.stream_chat_completion.call_args.kwargs.get('enable_thinking', False))
        fake.stream_chat_completion.side_effect = ba.ChatbotError('safe failure')
        with patch.object(ba, 'ModalLLMClient', return_value=fake):
            r = self.client.post('/api/chat/stream', json={'message': 'error'})
        self.assertIn('event: error', r.text)
        self.assertEqual(len(self.client.get('/api/chat/sessions').json()['sessions'][0]['messages']), 2)
        self.assertEqual(self.client.post('/api/chat/stream', json={'message': 'x', 'params': {'max_tokens': 1}}).status_code, 422)
        self.assertEqual(self.client.post('/api/chat/stream', json={'message': '  '}).status_code, 422)
        self.client.post('/api/chat/reset')
        self.assertEqual(self.client.get('/api/chat/sessions').json()['sessions'][0]['messages'], [])

    def test_stop_reset_while_network_blocked(self):
        entered, release, closed = threading.Event(), threading.Event(), threading.Event()
        def tokens(*args, **kwargs):
            try:
                entered.set()
                release.wait(3)
                yield 'late'
            finally:
                closed.set()
        fake = Mock()
        fake.stream_chat_completion.side_effect = tokens
        s = self.backend.session()
        with patch.object(ba, 'ModalLLMClient', return_value=fake):
            job = self.backend.begin_chat(s, 'hello', None, '', {})
            self.assertTrue(entered.wait(2))
            self.client.cookies.set('gemma_session', s.id)
            self.assertTrue(self.client.post('/api/chat/stop').json()['stopping'])
            self.client.post('/api/chat/reset')
            self.assertEqual(self.client.post('/api/chat/stream', json={'message': 'retry'}).status_code, 409)
            release.set()
            self.assertTrue(job.finished.wait(2))
        self.assertTrue(closed.is_set())
        self.assertEqual(s.messages, [])

    def test_va_config_start_and_live_checks(self):
        path = self.root/'audience.json'
        ba.ac.save_config(ba.ac.AudienceConfig(), path)
        load, save = ba.ac.load_config, ba.ac.save_config
        with patch.object(ba.ac, 'load_config', side_effect=lambda: load(path)), \
             patch.object(ba.ac, 'save_config', side_effect=lambda c: save(c, path)), \
             patch.object(ba.audience, 'is_running', return_value=False), \
             patch.object(ba.audience, 'start_worker', return_value='started') as start:
            r = self.client.post('/api/va/config', json={'config': {'game_name': 'new game'}})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(load(path).llm_max_tokens, 90)
            r = self.client.post('/api/va/start', json={'config': {'game_name': 'unsaved'}})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(load(path).game_name, 'unsaved')
            start.assert_called_once_with(listen=False, allow_live=False)
            self.assertEqual(self.client.post('/api/va/start', json={'live_ack': True}).status_code, 400)
            self.assertEqual(start.call_count, 1)
            self.assertEqual(self.client.post('/api/va/start', json={'live_ack': 'false'}).status_code, 422)
        for action in ['pause', 'resume', 'stop']:
            with patch.object(ba.audience, action+'_worker', return_value=action) as fn:
                self.assertEqual(self.client.post('/api/va/'+action).json()['message'], action)
                fn.assert_called_once()
        with patch.object(ba.audience, 'submit_cue', return_value='queued') as fn:
            self.assertEqual(self.client.post('/api/va/context', json={'text': 'boss defeated'}).status_code, 200)
            fn.assert_called_once_with('boss defeated')

    def test_twitch_config_preview_and_live(self):
        path = self.root/'twitch.json'
        ba.tc.save_config(ba.tc.BotConfig(channel='channel'), path)
        load, save = ba.tc.load_config, ba.tc.save_config
        with patch.object(ba.tc, 'load_config', side_effect=lambda: load(path)), \
             patch.object(ba.tc, 'save_config', side_effect=lambda c: save(c, path)), \
             patch.object(ba.twitch, 'is_running', return_value=False), \
             patch.object(ba.twitch, 'start_worker', return_value='started') as start, \
             patch.object(self.backend, 'twitch_account', return_value={'login': 'bot'}):
            self.assertEqual(self.client.post('/api/twitch/config', json={'config': {'persona': 'updated'}}).status_code, 200)
            self.assertEqual(load(path).queue_limit, 3)
            save(replace(load(path), dry_run=False), path)
            self.assertEqual(self.client.post('/api/twitch/start', json={}).status_code, 400)
            start.assert_not_called()
            self.assertEqual(self.client.post('/api/twitch/start', json={'live_ack': True}).status_code, 200)
            start.assert_called_once()
        self.assertIn('[DRY-RUN]', self.client.post('/api/twitch/preview', json={'question': 'FAQ?'}).json()['preview'])
        with patch.object(ba.twitch, 'stop_worker', return_value='stopped') as stop:
            self.assertEqual(self.client.post('/api/twitch/stop').status_code, 200)
            stop.assert_called_once()

    def test_oauth_lazy_and_guarded_and_shutdown_no_worker_stop(self):
        self.assertIsNone(self.backend.audience_auth)
        with patch.object(ba.audience, 'is_running', return_value=False), \
             patch.object(ba.AuthSettings, 'from_env'), patch.object(ba, 'AudienceAuth') as factory:
            manager = factory.return_value
            manager.start_oauth_flow.return_value = 'https://id.twitch.tv/oauth2/authorize'
            manager.snapshot.return_value = {'status': 'pending'}
            self.assertEqual(self.client.post('/api/va/oauth/connect/slot_1').status_code, 200)
            manager.start_oauth_flow.assert_called_once_with('slot_1')
            self.assertEqual(self.client.post('/api/va/oauth/disconnect/slot_1').status_code, 200)
            manager.disconnect_slot.assert_called_once_with('slot_1')
        with patch.object(ba.twitch, 'is_running', return_value=False), \
             patch.object(ba.AuthSettings, 'from_env'), patch.object(ba, 'AuthManager') as factory:
            manager = factory.return_value
            manager.begin.return_value = 'https://id.twitch.tv/oauth2/authorize'
            self.assertEqual(self.client.post('/api/twitch/oauth/prepare').status_code, 200)
            self.assertEqual(self.client.post('/api/twitch/oauth/revoke').status_code, 200)
            manager.disconnect.assert_called_once()
        with patch.object(ba.audience, 'is_running', return_value=True):
            self.assertEqual(self.client.post('/api/va/oauth/connect/slot_1').status_code, 409)
        with patch.object(ba.audience, 'stop_worker') as a, patch.object(ba.twitch, 'stop_worker') as t:
            self.backend.close()
            a.assert_not_called()
            t.assert_not_called()

    def test_origin_boundary_and_explicit_wake(self):
        self.assertEqual(self.client.post('/api/chat/reset', headers={'Origin': 'https://evil.example'}).status_code, 403)
        self.assertEqual(self.client.get('/api/gpu/status', headers={'Host': 'evil.example'}).status_code, 400)
        fake = Mock()
        fake.check_server_health.return_value = (True, 'ready')
        with patch.object(ba, 'ModalLLMClient', return_value=fake):
            self.assertTrue(self.client.post('/api/gpu/wake').json()['ok'])
        self.assertEqual(self.client.get('/api/gpu/status').json()['status'], 'ready')

if __name__ == '__main__':
    unittest.main(verbosity=2)

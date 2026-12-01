import unittest
from unittest.mock import patch
from app import launcher as l
from app.backend import demo, rules_only

class LauncherTests(unittest.TestCase):
    def test_preview_credentials_removed(self):
        env={'OPENAI_API_KEY':'fake','anthropic_api_key':'fake','GEMINI_API_KEY':'fake','GOOGLE_API_KEY':'fake','PATH':'test','TRUTIEPRO_MODE':'local'}
        self.assertEqual(l.child_environment('offline-preview',env),{'PATH':'test','TRUTIEPRO_MODE':'offline-preview'})
        self.assertEqual(len(env),6)
    def test_local_credentials_preserved(self):
        self.assertEqual(l.child_environment('local',{'OPENAI_API_KEY':'fake'}),{'OPENAI_API_KEY':'fake','TRUTIEPRO_MODE':'local'})
    def test_invalid_mode(self):
        with self.assertRaises(ValueError): l.child_environment('public',{})
    def test_loopback_command(self):
        cmd=l.command(8502)
        self.assertEqual(cmd[cmd.index('--server.address')+1],'127.0.0.1')
        self.assertEqual(cmd[cmd.index('--server.port')+1],'8502')
        self.assertEqual(cmd[cmd.index('--browser.gatherUsageStats')+1],'false')
    def test_invalid_port(self):
        for port in (0,1023,65536,'8501',True):
            with self.assertRaises(ValueError): l.command(port)
    def test_preflight(self):
        with patch('app.launcher.version',side_effect=lambda p:{'streamlit':'1.67.0','jsonschema':'4.26.0','altair':'mock','pandas':'mock'}[p]),patch('app.benchmark_dashboard.load',return_value={'groups':{'all':{'n':4000}},'cases':500}):
            self.assertEqual(l.preflight()['outputs'],4000)
    def test_preflight_wrong_version(self):
        with patch('app.launcher.version',return_value='0'):
            with self.assertRaises(ValueError): l.preflight()

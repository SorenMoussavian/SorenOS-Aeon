import importlib.util, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location('canary', Path(__file__).resolve().parents[1] / 'sorenos-public-free-canary.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class CanaryTests(unittest.TestCase):
    def test_paid_or_unknown_key_rejected(self):
        for v in (False, None, 'true', 1):
            with self.subTest(v=v), self.assertRaises(m.Blocked):
                m.key_state({'is_free_tier': v, 'is_management_key': False, 'usage': 0, 'byok_usage': 0})

    def test_management_key_rejected(self):
        with self.assertRaises(m.Blocked):
            m.key_state({'is_free_tier': True, 'is_management_key': True, 'usage': 0, 'byok_usage': 0})

    def test_missing_or_nonzero_meter_rejected(self):
        for d in ({'usage': 0}, {'usage': 1, 'byok_usage': 0}, {'usage': 0, 'byok_usage': 0.1}, {'usage': False, 'byok_usage': 0}):
            with self.subTest(d=d), self.assertRaises(m.Blocked):
                m.key_state({'is_free_tier': True, 'is_management_key': False, **d})

    def test_free_key_accepted(self):
        self.assertEqual(m.key_state({'is_free_tier': True, 'is_management_key': False, 'usage': 0, 'byok_usage': 0}), (0, 0))

    def test_env_allowlist(self):
        src = {'PATH':'/usr/bin', 'SORENOS_OPENROUTER_FREE_KEY':'fixture', 'GH_GLOBAL':'not-allowed', 'CODEX_AUTH':'not-allowed', 'OPENAI_API_KEY':'not-allowed', 'MCP_POSTHOG_TOKEN':'not-allowed', 'GITHUB_TOKEN':'not-allowed'}
        env = m.child_env(src, Path('/tmp/home'), Path('/tmp/scratch'))
        self.assertEqual(set(env), {'PATH','HOME','CODEX_HOME','TMPDIR','LANG','OPENROUTER_API_KEY','AEON_STRICT_MODEL','AEON_REQUIRE_OS_SANDBOX'})
        self.assertEqual(env['OPENROUTER_API_KEY'], 'fixture')
        self.assertEqual(env['AEON_STRICT_MODEL'], '1')
        self.assertEqual(env['AEON_REQUIRE_OS_SANDBOX'], '1')

    def test_config_pinned_and_no_native_auth(self):
        with tempfile.TemporaryDirectory() as t:
            h=Path(t); c=h/'.codex'; c.mkdir(); f=c/'config.toml'
            body='model="openrouter/free"\nmodel_provider="openrouter"\n[model_providers.openrouter]\nbase_url="https://openrouter.ai/api/v1"\nenv_key="OPENROUTER_API_KEY"\nwire_api="responses"\n'
            f.write_text(body); m.validate_config(h)
            f.write_text(body.replace('openrouter/free','openai/paid'))
            with self.assertRaises(m.Blocked): m.validate_config(h)
            f.write_text(body); (c/'auth.json').write_text('{}')
            with self.assertRaises(m.Blocked): m.validate_config(h)

    def test_envelope_requires_real_marker_and_tokens(self):
        self.assertEqual(m.verify_output(json.dumps({'result':'AEON_FREE_CANARY_OK','usage':{'output_tokens':3}})),3)
        for d in ({'result':'AEON_FREE_CANARY_OK','usage':{'output_tokens':0}}, {'result':'wrong','usage':{'output_tokens':3}}, {'result':'AEON_FREE_CANARY_OK','usage':{'output_tokens':True}}):
            with self.assertRaises(m.Blocked): m.verify_output(json.dumps(d))

    def test_no_model_call_when_key_gate_fails(self):
        with patch.object(m,'read_key_state',side_effect=m.Blocked('FREE_KEY_REQUIRED')), patch.object(m,'run_harness') as run:
            with self.assertRaises(m.Blocked): m.execute(Path('/fake'),Path('/fake'),{'SORENOS_OPENROUTER_FREE_KEY':'fixture','PATH':'/usr/bin'})
            run.assert_not_called()

    def test_no_paid_usage_after_call(self):
        with patch.object(m,'read_key_state',side_effect=[(0,0),m.Blocked('NONZERO_METER')]), patch.object(m,'validate_config'), patch.object(m,'run_harness',return_value=3) as run:
            with self.assertRaises(m.Blocked): m.execute(Path('/fake'),Path('/fake'),{'SORENOS_OPENROUTER_FREE_KEY':'fixture','PATH':'/usr/bin'})
            run.assert_called_once()

if __name__ == '__main__': unittest.main()

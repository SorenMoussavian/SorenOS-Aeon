#!/usr/bin/env python3
"""Isolated, manual OpenRouter free-route canary for the existing Aeon harness."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import urllib.request

MODEL = 'openrouter/free'
MARKER = 'AEON_FREE_CANARY_OK'

class Blocked(RuntimeError):
    pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def key_state(data):
    if not isinstance(data, dict) or data.get('is_free_tier') is not True or data.get('is_management_key') is not False:
        raise Blocked('FREE_NONMANAGEMENT_KEY_REQUIRED')
    meters = tuple(data.get(k) for k in ('usage', 'byok_usage'))
    if any(type(x) not in (int, float) or x != 0 for x in meters):
        raise Blocked('NONZERO_OR_UNKNOWN_METER')
    return meters

def read_key_state(key):
    req = urllib.request.Request('https://openrouter.ai/api/v1/key', headers={'Authorization': 'Bearer ' + key, 'Accept': 'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=15) as response:
            data = json.loads(response.read(65536))['data']
    except (OSError, ValueError, KeyError, TypeError):
        raise Blocked('KEY_METADATA_UNAVAILABLE') from None
    return key_state(data)

def child_env(source, home, scratch):
    if not source.get('SORENOS_OPENROUTER_FREE_KEY') or not source.get('PATH'):
        raise Blocked('MISSING_KEY_OR_PATH')
    return {
        'PATH': source['PATH'], 'HOME': str(home), 'CODEX_HOME': str(home / '.codex'),
        'TMPDIR': str(scratch), 'LANG': 'C.UTF-8',
        'OPENROUTER_API_KEY': source['SORENOS_OPENROUTER_FREE_KEY'],
        'AEON_STRICT_MODEL': '1', 'AEON_REQUIRE_OS_SANDBOX': '1',
    }

def validate_config(home):
    directory = home / '.codex'
    try:
        if (directory / 'auth.json').exists() or directory.is_symlink():
            raise Blocked('NATIVE_AUTH_PRESENT')
        config_path = directory / 'config.toml'
        if config_path.is_symlink():
            raise Blocked('CONFIG_SYMLINK')
        config = tomllib.loads(config_path.read_text())
        providers = config.get('model_providers', {})
        p = providers.get('openrouter', {})
        if (config.get('model') != MODEL or config.get('model_provider') != 'openrouter'
                or set(providers) != {'openrouter'} or config.get('mcp_servers')
                or p.get('base_url') != 'https://openrouter.ai/api/v1'
                or p.get('env_key') != 'OPENROUTER_API_KEY' or p.get('wire_api') != 'responses'):
            raise Blocked('PROVIDER_CONFIG_NOT_PINNED')
    except (OSError, ValueError, TypeError, AttributeError):
        raise Blocked('CONFIG_UNREADABLE') from None

def verify_output(raw):
    try:
        data = json.loads(raw)
        n = data['usage']['output_tokens']
        if data['result'].strip() != MARKER or type(n) is not int or n <= 0:
            raise Blocked('CANARY_RESULT_NOT_PROVEN')
        return n
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Blocked('CANARY_ENVELOPE_INVALID') from None

def run_harness(repo, home, source):
    with tempfile.TemporaryDirectory(prefix='aeon-free-', dir=home.parent) as temp:
        work = Path(temp)
        try:
            result = subprocess.run(
                ['bash', str(repo / 'harness-adapter/run-harness'), 'codex', '--mode', 'read-only',
                 '--model', MODEL, '--timeout', '120', '--no-compat-rules'],
                input='Return only AEON_FREE_CANARY_OK. Do not use any tools.',
                text=True, capture_output=True, timeout=150, cwd=work,
                env=child_env(source, home, work), check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise Blocked('HARNESS_START_OR_TIMEOUT') from None
        if result.returncode:
            # Never print raw provider output or auth material.
            raise Blocked('HARNESS_FAILED_' + str(result.returncode))
        return verify_output(result.stdout)

def execute(repo, home, source):
    key = source.get('SORENOS_OPENROUTER_FREE_KEY')
    if not key:
        raise Blocked('MISSING_FREE_KEY')
    before = read_key_state(key)
    validate_config(home)
    tokens = run_harness(repo, home, source)
    after = read_key_state(key)
    if after != before:
        raise Blocked('METER_CHANGED')
    return tokens

def main():
    try:
        repo = Path(os.environ['GITHUB_WORKSPACE']).resolve(strict=True)
        home = Path(os.environ['RUNNER_TEMP']).resolve(strict=True) / 'sorenos-free-home'
        tokens = execute(repo, home, os.environ)
        print(f'AEON_FREE_CANARY=PASS output_tokens={tokens} observed_key_meter=0')
        return 0
    except (Blocked, KeyError, OSError) as exc:
        # Blocked messages are fixed classifications. Do not display other errors.
        print('AEON_FREE_CANARY=BLOCKED ' + (str(exc) if isinstance(exc, Blocked) else 'RUNNER_CONTEXT_UNAVAILABLE'), file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())

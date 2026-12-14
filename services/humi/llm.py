"""Provider-agnostic LLM client for Humi.

One model, one call per turn. Uses only the standard library so the shared
hosting target needs no new dependency; Groq and any OpenAI-compatible
endpoint share the same request shape.
"""

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

# Known providers. `base_url` can always be overridden with LLM_BASE_URL.
PROVIDERS = {
    'groq': 'https://api.groq.com/openai/v1',
    'openai': 'https://api.openai.com/v1',
    'together': 'https://api.together.xyz/v1',
    'mistral': 'https://api.mistral.ai/v1',
    'openrouter': 'https://openrouter.ai/api/v1',
}

DEFAULT_MODEL = 'llama-3.3-70b-versatile'

USER_AGENT = 'Humi/1.0 (+https://humisense.com)'


class LLMError(Exception):
    """Raised when the provider cannot return a usable completion."""


def _validated_base_url(url):
    """Accept only http(s) endpoints for the LLM provider.

    urllib also speaks file:// and ftp://. A misconfigured or tampered
    LLM_BASE_URL of file:///etc/passwd would otherwise make the chatbot read
    local files and return them in its reply.
    """
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise LLMError('LLM_BASE_URL must be an http(s) URL')
    return url


class LLMService:
    """Thin wrapper around a single chat-completions endpoint."""

    def __init__(self, app=None):
        self._app = None
        self._api_key = ''
        self._model = DEFAULT_MODEL
        self._provider = 'groq'
        self._max_tokens = 260
        self._brief_tokens = 700
        self._temperature = 0.4
        self._timeout = 25
        self._base_url = PROVIDERS['groq']
        if app is not None:
            self.init_app(app)

    def init_app(self, app):
        self._app = app
        self._api_key = app.config.get('LLM_API_KEY', '') or ''
        self._model = app.config.get('LLM_MODEL') or DEFAULT_MODEL
        self._provider = (app.config.get('LLM_PROVIDER') or 'groq').lower()
        self._max_tokens = int(app.config.get('LLM_MAX_OUTPUT_TOKENS') or 260)
        self._brief_tokens = int(app.config.get('LLM_BRIEF_MAX_TOKENS') or 700)
        self._temperature = float(app.config.get('LLM_TEMPERATURE') or 0.4)
        self._timeout = int(app.config.get('LLM_TIMEOUT') or 25)
        base = app.config.get('LLM_BASE_URL') or PROVIDERS.get(self._provider)
        self._base_url = _validated_base_url((base or PROVIDERS['groq']).rstrip('/'))

    @property
    def configured(self):
        """True when a key is present, so callers can skip the network."""
        return bool(self._api_key)

    @property
    def model(self):
        return self._model

    def _chat(self, messages, max_tokens, temperature=None):
        payload = {
            'model': self._model,
            'messages': messages,
            'max_tokens': max_tokens,
            'temperature': self._temperature if temperature is None else temperature,
            'stream': False,
        }
        request = urllib.request.Request(
            self._base_url + '/chat/completions',
            data=json.dumps(payload).encode('utf-8'),
            headers={
                'Authorization': 'Bearer ' + self._api_key,
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                # OpenRouter asks for these; harmless elsewhere.
                'HTTP-Referer': 'https://humisense.com',
                'X-Title': 'Humi',
                # urllib defaults to "Python-urllib/3.x", which Cloudflare
                # blocks outright on some providers (Groq answers 403 with
                # error 1010 before the request ever reaches the API, so the
                # key is never checked). Any real identifier avoids that.
                'User-Agent': USER_AGENT,
            },
            method='POST',
        )

        started = time.time()
        try:
            # Scheme is pinned to http(s) in _validated_base_url at construction.
            with urllib.request.urlopen(request, timeout=self._timeout) as response:  # nosec B310
                body = response.read().decode('utf-8')
        except urllib.error.HTTPError as exc:
            detail = ''
            try:
                detail = exc.read().decode('utf-8')[:300]
            except Exception:
                pass
            logger.warning('Humi LLM HTTP %s: %s', exc.code, detail)
            raise LLMError('provider returned %s' % exc.code)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logger.warning('Humi LLM transport error: %s', exc)
            raise LLMError('provider unreachable')

        elapsed_ms = int((time.time() - started) * 1000)

        try:
            data = json.loads(body)
            content = data['choices'][0]['message']['content']
            usage = data.get('usage') or {}
        except (ValueError, KeyError, IndexError, TypeError):
            logger.warning('Humi LLM malformed response: %s', body[:300])
            raise LLMError('malformed response')

        if not content or not content.strip():
            raise LLMError('empty completion')

        return {
            'content': content.strip(),
            'prompt_tokens': int(usage.get('prompt_tokens') or 0),
            'completion_tokens': int(usage.get('completion_tokens') or 0),
            'model': data.get('model') or self._model,
            'latency_ms': elapsed_ms,
        }

    def reply(self, system_prompt, messages):
        """A normal conversational turn."""
        return self._chat(
            [{'role': 'system', 'content': system_prompt}] + messages,
            self._max_tokens,
        )

    def brief(self, system_prompt, messages):
        """A project brief, which legitimately needs more room."""
        return self._chat(
            [{'role': 'system', 'content': system_prompt}] + messages,
            self._brief_tokens,
            temperature=0.3,
        )

    def summarize(self, text):
        """Collapse older turns into a compact summary."""
        return self._chat(
            [
                {'role': 'system', 'content':
                    'Summarise the conversation for a colleague in at most 60 words. '
                    'Keep only: industry, business type, the operational problem, '
                    'desired outcome, and any solution already recommended. '
                    'Write facts only, no pleasantries.'},
                {'role': 'user', 'content': text},
            ],
            160,
            temperature=0.2,
        )


llm = LLMService()

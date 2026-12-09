"""Thin Gemini wrapper: JSON-schema output, retry with backoff, token/time accounting."""
import json
import os
import random
import threading
import time

from google import genai
from google.genai import types

DEFAULT_MODEL = os.environ.get('RFQX_MODEL', 'gemini-3.5-flash-lite')
# list prices, USD per 1M tokens (used only to price the run "as if paid"; the run itself used the free tier)
PRICE_IN, PRICE_OUT = 0.30, 2.50


class LLM:
    def __init__(self, model=DEFAULT_MODEL, api_key=None):
        key = api_key or os.environ.get('GEMINI_API_KEY')
        if not key:
            raise RuntimeError('Set GEMINI_API_KEY (Google AI Studio key).')
        self.client = genai.Client(api_key=key)
        self.model = model
        self.lock = threading.Lock()
        self.retries = 0
        self.wait_s = 0.0

    def call(self, parts, schema, system=None, max_tries=8):
        """Returns (parsed_json, usage dict with in/out tokens and seconds)."""
        cfg = types.GenerateContentConfig(response_mime_type='application/json', response_schema=schema,
                                          system_instruction=system, temperature=0.0)
        t0 = time.time()
        for attempt in range(max_tries):
            try:
                r = self.client.models.generate_content(model=self.model, contents=parts, config=cfg)
                u = r.usage_metadata
                usage = {'in': u.prompt_token_count or 0,
                         'out': (u.candidates_token_count or 0) + (getattr(u, 'thoughts_token_count', 0) or 0),
                         'sec': round(time.time() - t0, 2), 'tries': attempt + 1}
                return json.loads(r.text), usage
            except Exception as e:  # rate limit / overload / transient parse problems
                msg = str(e)
                transient = any(x in msg for x in ('429', '503', '500', 'RESOURCE_EXHAUSTED', 'UNAVAILABLE', 'overloaded')) \
                    or isinstance(e, json.JSONDecodeError)
                if not transient or attempt == max_tries - 1:
                    raise
                delay = min(60, 2 ** attempt * 2) + random.random()
                with self.lock:
                    self.retries += 1
                    self.wait_s += delay
                time.sleep(delay)


def cost_usd(tokens_in, tokens_out):
    return tokens_in / 1e6 * PRICE_IN + tokens_out / 1e6 * PRICE_OUT

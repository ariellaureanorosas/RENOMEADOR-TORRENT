import json
import os
import time

# Determina o diretório raiz do projeto (dois níveis acima de core/cache.py)
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
CACHE_FILE = os.path.join(PROJECT_ROOT, 'config', 'cache.json')
CACHE_TTL = 60 * 60 * 24 * 7  # 7 dias

class Cache:
    def __init__(self):
        self.cache = self._load()

    def _load(self):
        if os.path.exists(CACHE_FILE):
            try:
                with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return {}
        return {}

    def _save(self):
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        with open(CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.cache, f, indent=2)

    def get(self, key):
        entry = self.cache.get(key)
        if entry and (time.time() - entry['timestamp'] < CACHE_TTL):
            return entry['value']
        return None

    def set(self, key, value):
        self.cache[key] = {
            'value': value,
            'timestamp': time.time()
        }
        self._save()
import requests
import logging
import re
from core.cache import Cache

class TMDBClient:
    BASE_URL = "https://api.themoviedb.org/3"
    API_KEY = None
    LANGUAGE = "pt-BR"

    def __init__(self, api_key, language="pt-BR"):
        self.API_KEY = api_key
        self.LANGUAGE = language
        self.cache = Cache()

    def search_tv(self, query, first_air_date_year=None):
        cache_key = f"tv_search_{query}_{first_air_date_year}_{self.LANGUAGE}"
        cached = self.cache.get(cache_key)
        if cached:
            return cached

        params = {
            'api_key': self.API_KEY,
            'query': query,
            'language': self.LANGUAGE,
            'page': 1
        }
        if first_air_date_year:
            params['first_air_date_year'] = first_air_date_year

        try:
            resp = requests.get(f"{self.BASE_URL}/search/tv", params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            results = data.get('results', [])
            self.cache.set(cache_key, results)
            return results
        except Exception as e:
            logging.error(f"Erro na busca de série: {e}")
            return []

    def search_movie(self, query, year=None):
        cache_key = f"movie_search_{query}_{year}_{self.LANGUAGE}"
        cached = self.cache.get(cache_key)
        if cached:
            return cached

        params = {
            'api_key': self.API_KEY,
            'query': query,
            'language': self.LANGUAGE,
            'page': 1
        }
        if year:
            params['year'] = year

        try:
            resp = requests.get(f"{self.BASE_URL}/search/movie", params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            results = data.get('results', [])
            self.cache.set(cache_key, results)
            return results
        except Exception as e:
            logging.error(f"Erro na busca de filme: {e}")
            return []

    def get_episode_details(self, tv_id, season, episode):
        cache_key = f"episode_{tv_id}_{season}_{episode}_{self.LANGUAGE}"
        cached = self.cache.get(cache_key)
        if cached:
            return cached

        try:
            url = f"{self.BASE_URL}/tv/{tv_id}/season/{season}/episode/{episode}"
            params = {'api_key': self.API_KEY, 'language': self.LANGUAGE}
            resp = requests.get(url, params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            episode_name = data.get('name')
            self.cache.set(cache_key, episode_name)
            return episode_name
        except Exception as e:
            logging.error(f"Erro ao buscar episódio: {e}")
            return None

    # ---------- Estratégias inteligentes ----------

    def _generate_search_strategies(self, title):
        """
        Gera variações do título para tentar em ordem de prioridade.
        Retorna lista de (título_variação, bonus_confiança).
        """
        strategies = []
        title = title.strip()

        # 1. Título como está
        strategies.append((title, 25))

        # 2. Remove palavras curtas isoladas no início (artigos/preposições soltos)
        cleaned = re.sub(r'^(o|a|os|as|um|uma|the|el|la|los|las)\s+', '', title, flags=re.IGNORECASE)
        if cleaned != title:
            strategies.append((cleaned, 20))

        # 3. Só as primeiras 3 palavras (caso o título seja muito longo)
        words = title.split()
        if len(words) > 3:
            strategies.append((' '.join(words[:3]), 10))

        # 4. Só as primeiras 2 palavras
        if len(words) > 2:
            strategies.append((' '.join(words[:2]), 5))

        # 5. Tradução automática de termos comuns PT→EN
        translations = {
            'todo mundo odeia': 'everybody hates',
            'todo mundo': 'everybody',
            'odeia': 'hates',
            'o mundo': 'the world',
            'a casa': 'the house',
            'os jovens': 'the young',
            'a família': 'the family',
            'minha mãe': 'my mother',
            'meu pai': 'my father',
            'o rei': 'the king',
            'a rainha': 'the queen',
            'como eu': 'how i',
            'por que': 'why',
        }
        title_lower = title.lower()
        for pt, en in translations.items():
            if pt in title_lower:
                translated = re.sub(pt, en, title_lower, flags=re.IGNORECASE)
                # Capitalizar apropriadamente
                translated = ' '.join(w.capitalize() for w in translated.split())
                strategies.append((translated, 15))
                break

        # Remove duplicatas mantendo ordem
        seen = set()
        unique = []
        for s in strategies:
            if s[0].lower() not in seen and len(s[0]) >= 2:
                seen.add(s[0].lower())
                unique.append(s)

        return unique

    def smart_search_tv(self, raw_title, season=None, episode=None):
        """
        Busca série com múltiplas estratégias automáticas antes de desistir.
        Retorna (resultado, confiança) onde confiança é 0-100.
        """
        strategies = self._generate_search_strategies(raw_title)

        for strategy_title, confidence_modifier in strategies:
            results = self.search_tv(strategy_title)
            if results:
                best = results[0]
                confidence = min(95, 70 + confidence_modifier)
                logging.info(f"Encontrado com estratégia '{strategy_title}': {best.get('name')}")
                return best, confidence

        # Última tentativa: busca na API em inglês
        if self.LANGUAGE != 'en-US':
            original_lang = self.LANGUAGE
            self.LANGUAGE = 'en-US'
            for strategy_title, _ in strategies[:2]:
                results = self.search_tv(strategy_title)
                if results:
                    self.LANGUAGE = original_lang
                    return results[0], 50
            self.LANGUAGE = original_lang

        return None, 0

    def smart_search_movie(self, raw_title, year=None):
        """Equivalente para filmes."""
        strategies = self._generate_search_strategies(raw_title)
        for strategy_title, confidence_modifier in strategies:
            results = self.search_movie(strategy_title, year)
            if results:
                return results[0], min(95, 65 + confidence_modifier)
        return None, 0
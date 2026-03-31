import re
import os
import logging
import guessit

# Padrões de lixo comuns em torrents brasileiros
TRASH_PATTERNS = [
    r'\bwww\.[a-z0-9\-]+\.(com|net|org|br|to|me)\b',  # domínios web
    r'\btor?r?ent[a-z0-9\-]*\.(com|net|br)\b',        # sites de torrent
    r'\bdublado\b',                                    # tag de dublagem
    r'\blegendado\b',
    r'\bdual.?audio\b',
    r'\bnacional\b',
    r'\bdownload\b',
    r'\bhdtv\b', r'\bweb.?dl\b', r'\bbluray\b', r'\bbdrip\b',
    r'\b(480|720|1080|2160)p\b',
    r'\bx\.?26[45]\b', r'\bhevc\b', r'\bavc\b',
    r'\b(aac|ac3|dts|mp3|5\.1|7\.1)\b',
    r'\b(pt|br|eng|por)\b',
    r'\bremux\b', r'\bhdr\b', r'\bdolby\b',
    r'-\s*[A-Z0-9]{2,10}$',  # release group no final
]

class Parser:
    @staticmethod
    def clean_filename(filename):
        """Remove lixo do nome antes do parsing para melhorar extração do título."""
        name = os.path.splitext(filename)[0]

        # Normaliza separadores: pontos e underscores viram espaços, mas preserva padrões de episódio
        # Substitui ponto entre letras por espaço (mas não entre números)
        name = re.sub(r'(?<![0-9])\.(?![0-9])', ' ', name)
        name = re.sub(r'_', ' ', name)

        # Remove o trecho após " - " que contém domínios ou lixo
        name = re.sub(r'\s*-\s*www\.[^\s]+.*$', '', name, flags=re.IGNORECASE)
        name = re.sub(r'\s*-\s*[A-Z0-9]+\.(COM|NET|ORG|BR|TO|ME)\b.*$', '', name, flags=re.IGNORECASE)

        # Remove padrões de lixo um por um
        for pattern in TRASH_PATTERNS:
            name = re.sub(pattern, '', name, flags=re.IGNORECASE)

        # Limpa espaços duplos e pontuação no início/fim
        name = re.sub(r'\s{2,}', ' ', name).strip(' -_.')
        return name

    @staticmethod
    def normalize_episode_pattern(filename):
        """
        Normaliza padrões alternativos de episódio para o formato padrão SxxExx.
        Cobre: T01E15, 1x15, EP015, E15, Episodio 15, Cap 15, etc.
        """
        name = filename

        # T01E15 → S01E15
        name = re.sub(r'\bT(\d{1,2})E(\d{1,3})\b', r'S\1E\2', name, flags=re.IGNORECASE)

        # 1x15 ou 01x15 → S01E15
        name = re.sub(r'\b(\d{1,2})[xX](\d{1,3})\b',
                      lambda m: f"S{m.group(1).zfill(2)}E{m.group(2).zfill(2)}", name)

        # EP015 ou EP15 → E015 (deixar guessit completar)
        name = re.sub(r'\bEP(\d{1,3})\b', r'E\1', name, flags=re.IGNORECASE)

        # Episodio 15 / Episódio 15 / Capitulo 15
        name = re.sub(r'\b(epis[oó]dio|capitulo|cap\.?)\s*(\d{1,3})\b',
                      r'E\2', name, flags=re.IGNORECASE)

        return name

    @staticmethod
    def extract_title_manually(cleaned_name):
        """
        Extrai o título manualmente quando o guessit falha.
        Pega tudo que vem ANTES do padrão de temporada/episódio.
        """
        # Padrões que marcam onde o título termina
        episode_markers = [
            r'S\d{1,2}E\d{1,3}',       # S01E01
            r'T\d{1,2}E\d{1,3}',       # T01E01
            r'\d{1,2}[xX]\d{1,3}',     # 1x01
            r'E\d{2,3}\b',             # E01
            r'\b\d{4}\b',              # ano (para filmes)
        ]
        pattern = '|'.join(f'({p})' for p in episode_markers)
        match = re.search(pattern, cleaned_name, re.IGNORECASE)
        if match:
            title = cleaned_name[:match.start()].strip(' -_.')
            return title
        return cleaned_name.strip()

    @staticmethod
    def parse_filename(filename):
        """
        Método principal: normaliza, limpa e extrai informações do nome do arquivo.
        Retorna um dicionário com os dados normalizados.
        """
        try:
            # Passo 1: normalizar padrões alternativos de episódio
            normalized = Parser.normalize_episode_pattern(filename)

            # Passo 2: limpar lixo
            cleaned = Parser.clean_filename(normalized)

            # Passo 3: tentar guessit no nome limpo
            info = guessit.guessit(cleaned)

            result = {
                'title': info.get('title'),
                'season': info.get('season'),
                'episode': info.get('episode'),
                'episode_title': info.get('episode_title'),
                'year': info.get('year'),
                'quality': info.get('screen_size'),
                'source': info.get('source'),
                'codec': info.get('video_codec'),
                'type': info.get('type'),
                'original_filename': filename,
                'cleaned_name': cleaned
            }

            # Passo 4: se guessit não extraiu título, fazer extração manual
            if not result['title'] or len(result['title']) < 2:
                result['title'] = Parser.extract_title_manually(cleaned)
                logging.warning(f"Guessit falhou no título, extração manual: '{result['title']}' de '{cleaned}'")

            # Passo 5: inferir tipo
            if result['type'] is None:
                if result['season'] is not None or result['episode'] is not None:
                    result['type'] = 'episode'
                else:
                    result['type'] = 'movie'

            if result['type'] == 'episode' and result['season'] is None:
                result['season'] = 1

            logging.info(f"Parsed '{filename}' → título='{result['title']}' S{result['season']}E{result['episode']}")
            return result

        except Exception as e:
            logging.error(f"Erro ao fazer parsing de {filename}: {e}")
            return {'title': os.path.splitext(filename)[0], 'type': 'unknown', 'original_filename': filename}

    @staticmethod
    def is_video_file(filename):
        return os.path.splitext(filename)[1].lower() in ['.mkv', '.mp4', '.avi', '.mov', '.ts', '.m2ts']

    @staticmethod
    def is_suspicious(filename):
        name_lower = filename.lower()
        suspicious = ['1xbet', 'xbet', 'promo', 'casino', 'bonus', 'dinheiro_livre']
        return any(s in name_lower for s in suspicious)
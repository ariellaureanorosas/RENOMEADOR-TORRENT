import re

def sanitize_filename(name):
    """Remove caracteres inválidos para nomes de arquivo no Windows e Linux."""
    name = re.sub(r'[\\/:*?"<>|]', '', name)
    name = name.strip('. ')
    name = re.sub(r'\s+', ' ', name)
    return name[:200]

class SafeDict(dict):
    def __missing__(self, key):
        return ''
import os
import re
import logging
from utils.undo_manager import UndoManager
from utils.helpers import sanitize_filename

class SafeDict(dict):
    def __missing__(self, key):
        return ''

class Renamer:
    def __init__(self, undo_manager=None):
        self.undo_manager = undo_manager or UndoManager()

    def generate_new_name(self, file_info, template, metadata=None):
        """
        Gera novo nome baseado no template e nos metadados.
        file_info: dicionário do parser (deve conter 'original_path')
        metadata: dicionário com dados da API (título oficial, nome do episódio, etc.)
        Retorna o nome do arquivo com extensão (já incluso no template).
        """
        # Extrai extensão COM o ponto (ex: '.mkv')
        ext = os.path.splitext(file_info['original_path'])[1]       # '.mkv'
        ext_no_dot = ext.lstrip('.')                                  # 'mkv'

        # Título: prioridade para metadata, senão usa o do parser
        title = (metadata or {}).get('title') or file_info.get('title', 'Desconhecido')
        # Remove pontos extras
        title = title.replace('.', ' ').strip()

        # Prepara dicionário de valores com fallback para string vazia
        values = SafeDict({
            'titulo': title,
            'temporada': str(file_info.get('season', 1)).zfill(2),
            'episodio': str(file_info.get('episode', 1)).zfill(2),
            'nome_ep': (metadata or {}).get('episode_name', ''),
            'ano': str((metadata or {}).get('year', file_info.get('year', ''))) or '',
            'qualidade': file_info.get('quality', ''),
            'codec': file_info.get('codec', ''),
            'ext': ext_no_dot   # <-- SEM ponto, só 'mkv'
        })

        new_name = template.format_map(values)

        # Limpeza de separadores duplicados quando campos estão vazios
        # Ex: 'Reacher - S01E01 - .mkv' vira 'Reacher - S01E01.mkv'
        new_name = re.sub(r'\s*-\s*\.', '.', new_name)
        new_name = re.sub(r'\s{2,}', ' ', new_name).strip(' -_.')

        # Sanitiza caracteres inválidos e retorna (já com extensão)
        return sanitize_filename(new_name)

    def rename_files(self, file_list, destination_folder=None):
        """
        Renomeia uma lista de arquivos.
        file_list: lista de dicionários com 'original_path', 'new_name' e 'row' (índice da linha)
        Retorna lista de ações, cada ação contendo 'from', 'to', 'success', 'row'.
        """
        actions = []
        for item in file_list:
            orig = item['original_path']
            new = item['new_name']
            row = item.get('row', -1)

            if destination_folder:
                new_path = os.path.join(destination_folder, os.path.basename(new))
            else:
                new_path = os.path.join(os.path.dirname(orig), os.path.basename(new))

            # Se o novo nome já existir, adiciona um sufixo numérico
            base, ext = os.path.splitext(new_path)
            counter = 1
            while os.path.exists(new_path):
                new_path = f"{base} ({counter}){ext}"
                counter += 1

            try:
                os.rename(orig, new_path)
                logging.info(f"Renomeado: {orig} -> {new_path}")
                actions.append({'from': orig, 'to': new_path, 'success': True, 'row': row})
            except Exception as e:
                logging.error(f"Falha ao renomear {orig}: {e}")
                actions.append({'from': orig, 'to': None, 'success': False, 'row': row})

        # Registra no UndoManager apenas as ações bem-sucedidas
        successful_actions = [a for a in actions if a['success']]
        if successful_actions:
            self.undo_manager.push(successful_actions)

        return actions

    def rename_folder(self, folder_path, title, season=None, year=None):
        """
        Renomeia uma pasta após os arquivos dentro dela terem sido processados.
        Retorna o novo path da pasta ou None em caso de falha.
        """
        parent = os.path.dirname(folder_path)

        if season is not None:
            new_folder_name = f"{title} - Temporada {str(season).zfill(2)}"
        elif year:
            new_folder_name = f"{title} ({year})"
        else:
            new_folder_name = title

        new_folder_name = sanitize_filename(new_folder_name)
        new_folder_path = os.path.join(parent, new_folder_name)

        # Evitar conflito de nome
        if os.path.exists(new_folder_path) and new_folder_path != folder_path:
            counter = 1
            base = new_folder_path
            while os.path.exists(new_folder_path):
                new_folder_path = f"{base} ({counter})"
                counter += 1

        try:
            os.rename(folder_path, new_folder_path)
            logging.info(f"Pasta renomeada: {folder_path} -> {new_folder_path}")
            # Registrar no undo como uma ação especial (lista com um item)
            self.undo_manager.push([{'from': folder_path, 'to': new_folder_path}])
            return new_folder_path
        except Exception as e:
            logging.error(f"Falha ao renomear pasta {folder_path}: {e}")
            return None
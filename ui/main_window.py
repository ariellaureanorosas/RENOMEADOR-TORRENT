import os
import logging
import re
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QPushButton, QFileDialog, QTableWidget, QTableWidgetItem,
                             QHeaderView, QProgressBar, QStatusBar, QMessageBox,
                             QCheckBox, QMenuBar, QMenu)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QAction, QDragEnterEvent, QDropEvent

from core.parser import Parser
from core.api_client import TMDBClient
from core.renamer import Renamer
from ui.settings_dialog import SettingsDialog
from ui.manual_search_dialog import ManualSearchDialog
from utils.undo_manager import UndoManager
from utils.helpers import sanitize_filename, SafeDict

# Thread para carregar arquivos
class FileLoaderThread(QThread):
    finished = pyqtSignal(list)

    def __init__(self, paths):
        super().__init__()
        self.paths = paths

    def run(self):
        files = []
        for path in self.paths:
            if os.path.isfile(path) and Parser.is_video_file(path):
                files.append(path)
            elif os.path.isdir(path):
                for root, _, filenames in os.walk(path):
                    for f in filenames:
                        if Parser.is_video_file(f):
                            files.append(os.path.join(root, f))
        self.finished.emit(files)

# Thread para buscar metadados com fallback manual
class MetadataFetchThread(QThread):
    result_ready = pyqtSignal(int, str, str, int)        # row, proposed, status, confidence
    needs_manual_input = pyqtSignal(int, str)             # row, título_detectado (para fallback manual)
    progress_update = pyqtSignal(int, int)                # atual, total

    def __init__(self, files_data, api_client, settings):
        super().__init__()
        self.files_data = files_data
        self.api_client = api_client
        self.settings = settings

    def run(self):
        total = len(self.files_data)
        for row, data in enumerate(self.files_data):
            self.progress_update.emit(row + 1, total)
            parsed = data['parsed']
            proposed = data['original']
            status = "Não encontrado"
            confidence = 0

            try:
                if parsed.get('type') == 'episode':
                    result, conf = self.api_client.smart_search_tv(
                        parsed['title'],
                        parsed.get('season'),
                        parsed.get('episode')
                    )
                    if result:
                        tv_id = result['id']
                        official_title = result.get('name', parsed['title'])
                        season = parsed.get('season', 1)
                        episode = parsed.get('episode', 1)
                        ep_name = self.api_client.get_episode_details(tv_id, season, episode) or ''

                        template = self.settings.get('template', '{titulo} - S{temporada}E{episodio} - {nome_ep}.{ext}')
                        ext = os.path.splitext(data['original'])[1].lstrip('.')

                        values = SafeDict({
                            'titulo': official_title,
                            'temporada': str(season).zfill(2),
                            'episodio': str(episode).zfill(2),
                            'nome_ep': ep_name,
                            'ext': ext
                        })
                        proposed = sanitize_filename(template.format_map(values))
                        # Limpar separador duplo se nome_ep vazio
                        proposed = re.sub(r'\s*-\s*\.', '.', proposed)
                        # Garantir que a extensão esteja presente
                        if not proposed.endswith('.' + ext):
                            proposed += '.' + ext

                        status = "Encontrado"
                        confidence = conf
                        data['metadata'] = {
                            'title': official_title,
                            'episode_name': ep_name,
                            'year': result.get('first_air_date', '')[:4]
                        }
                    else:
                        # Nenhuma estratégia funcionou → emitir sinal para fallback manual
                        self.needs_manual_input.emit(row, parsed.get('title', ''))

                elif parsed.get('type') == 'movie':
                    result, conf = self.api_client.smart_search_movie(
                        parsed['title'], parsed.get('year')
                    )
                    if result:
                        official_title = result.get('title', parsed['title'])
                        year = result.get('release_date', '')[:4]
                        template = self.settings.get('movie_template', '{titulo} ({ano}).{ext}')
                        ext = os.path.splitext(data['original'])[1].lstrip('.')
                        values = SafeDict({'titulo': official_title, 'ano': year, 'ext': ext})
                        proposed = sanitize_filename(template.format_map(values))
                        if not proposed.endswith('.' + ext):
                            proposed += '.' + ext
                        status = "Encontrado"
                        confidence = conf
                        data['metadata'] = {'title': official_title, 'year': year}
                    else:
                        self.needs_manual_input.emit(row, parsed.get('title', ''))

            except Exception as e:
                logging.error(f"Erro metadados {data['original']}: {e}")
                status = "Erro na API"
                self.needs_manual_input.emit(row, parsed.get('title', ''))

            self.result_ready.emit(row, proposed, status, confidence)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Renomeador Inteligente de Mídia")
        self.setGeometry(100, 100, 900, 600)

        self.undo_manager = UndoManager()
        self.renamer = Renamer(self.undo_manager)
        self.settings = self.load_settings()
        self.api_client = None
        if self.settings.get('tmdb_key'):
            self.api_client = TMDBClient(self.settings['tmdb_key'], self.settings.get('language', 'pt-BR'))

        self.files_data = []  # Lista de dicionários com informações dos arquivos
        self.metadata_thread = None
        self._manual_overrides = {}  # {row: {'api_result': ..., 'manual_title': ...}} e também 'global_override'

        self.init_ui()
        self.setAcceptDrops(True)

    def init_ui(self):
        # Menu
        menubar = self.menuBar()
        file_menu = menubar.addMenu("&Arquivo")
        open_action = QAction("Abrir pasta...", self)
        open_action.triggered.connect(self.open_folder)
        file_menu.addAction(open_action)

        settings_action = QAction("Configurações", self)
        settings_action.triggered.connect(self.open_settings)
        file_menu.addAction(settings_action)

        # Widget central
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # Botões superiores
        btn_layout = QHBoxLayout()
        self.btn_add = QPushButton("Adicionar arquivos/pastas")
        self.btn_add.clicked.connect(self.add_files)
        self.btn_rename = QPushButton("Renomear selecionados")
        self.btn_rename.clicked.connect(self.rename_selected)
        self.btn_rename_all = QPushButton("Renomear todos")
        self.btn_rename_all.clicked.connect(self.rename_all)
        self.btn_undo = QPushButton("Desfazer")
        self.btn_undo.clicked.connect(self.undo)
        btn_layout.addWidget(self.btn_add)
        btn_layout.addWidget(self.btn_rename)
        btn_layout.addWidget(self.btn_rename_all)
        btn_layout.addWidget(self.btn_undo)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        # Tabela
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Original", "Proposto", "Status", "Confiança", "Selecionar"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

        # Barra de progresso e status
        self.progress = QProgressBar()
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        paths = [url.toLocalFile() for url in event.mimeData().urls()]
        self.load_files(paths)

    def open_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Selecionar pasta")
        if folder:
            self.load_files([folder])

    def add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Selecionar arquivos", "", "Vídeos (*.mkv *.mp4 *.avi *.mov *.ts *.m2ts)")
        if files:
            self.load_files(files)

    def load_files(self, paths):
        self.progress.show()
        self.progress.setRange(0, 0)  # Modo indeterminado
        self.loader = FileLoaderThread(paths)
        self.loader.finished.connect(self.on_files_loaded)
        self.loader.start()

    def on_files_loaded(self, file_paths):
        self.progress.hide()

        # Filtrar arquivos suspeitos
        suspicious = []
        safe = []
        for path in file_paths:
            if Parser.is_suspicious(os.path.basename(path)):
                suspicious.append(path)
            else:
                safe.append(path)

        if suspicious:
            msg = "\n".join(os.path.basename(f) for f in suspicious[:20])
            if len(suspicious) > 20:
                msg += f"\n... e mais {len(suspicious)-20} arquivos"
            QMessageBox.warning(self, "Arquivos suspeitos detectados",
                f"Os seguintes arquivos foram ignorados por parecerem propaganda ou malware:\n\n{msg}")

        # Para cada arquivo seguro, fazer parsing e preparar linha na tabela
        self.files_data.clear()
        self.table.setRowCount(0)
        for path in safe:
            filename = os.path.basename(path)
            parsed = Parser.parse_filename(filename)
            self.files_data.append({
                'path': path,
                'original': filename,
                'parsed': parsed,
                'proposed': filename,  # inicialmente igual ao original
                'status': 'Aguardando',
                'confidence': 0,
                'metadata': None
            })
            self.add_table_row(self.files_data[-1])
        self.status_bar.showMessage(f"{len(safe)} arquivos carregados. {len(suspicious)} ignorados.")

        # Iniciar busca de metadados automaticamente
        self.fetch_metadata_for_all()

    def add_table_row(self, data):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(data['original']))
        self.table.setItem(row, 1, QTableWidgetItem(data['proposed']))
        self.table.setItem(row, 2, QTableWidgetItem(data['status']))
        self.table.setItem(row, 3, QTableWidgetItem(f"{data['confidence']}%"))
        chk = QCheckBox()
        chk.setChecked(True)
        self.table.setCellWidget(row, 4, chk)

    def fetch_metadata_for_all(self):
        if not self.api_client:
            QMessageBox.warning(self, "API não configurada", "Configure a chave da TMDB nas configurações.")
            return

        # Desabilitar botões durante a busca
        self.btn_rename.setEnabled(False)
        self.btn_rename_all.setEnabled(False)
        self.btn_add.setEnabled(False)
        self.progress.show()
        self.progress.setRange(0, len(self.files_data))
        self._manual_overrides.clear()

        self.metadata_thread = MetadataFetchThread(self.files_data, self.api_client, self.settings)
        self.metadata_thread.result_ready.connect(self.on_metadata_result)
        self.metadata_thread.needs_manual_input.connect(self.on_needs_manual)
        self.metadata_thread.progress_update.connect(lambda cur, tot: self.progress.setValue(cur))
        self.metadata_thread.finished.connect(self.on_metadata_finished)
        self.metadata_thread.start()

    def on_metadata_result(self, row, proposed, status, confidence):
        if row < self.table.rowCount():
            self.table.item(row, 1).setText(proposed)
            self.table.item(row, 2).setText(status)
            self.table.item(row, 3).setText(f"{confidence}%")
            self.files_data[row]['proposed'] = proposed
            self.files_data[row]['status'] = status

    def on_metadata_finished(self):
        self.progress.hide()
        self.btn_rename.setEnabled(True)
        self.btn_rename_all.setEnabled(True)
        self.btn_add.setEnabled(True)
        self.status_bar.showMessage("Busca de metadados concluída.")

    def on_needs_manual(self, row, detected_title):
        """
        Chamado quando TODAS as estratégias automáticas falharam.
        Verifica se já temos um override definido (pelo "aplicar a todos").
        Se não, abre o diálogo manual.
        """
        # Verificar se já foi definido um override global ("aplicar a todos")
        if 'global_override' in self._manual_overrides:
            override = self._manual_overrides['global_override']
            self._apply_manual_override(row, override)
            return

        # Parar thread momentaneamente para não abrir múltiplos diálogos
        original_filename = self.files_data[row]['original']
        dlg = ManualSearchDialog(original_filename, detected_title, self.api_client, self.settings, self)

        if dlg.exec():
            api_result, manual_title, apply_all = dlg.get_selected()
            override = {'api_result': api_result, 'manual_title': manual_title}
            if apply_all:
                self._manual_overrides['global_override'] = override
            self._manual_overrides[row] = override
            self._apply_manual_override(row, override)

    def _apply_manual_override(self, row, override):
        parsed = self.files_data[row]['parsed']
        ext = os.path.splitext(self.files_data[row]['original'])[1].lstrip('.')
        api_result = override.get('api_result')
        manual_title = override.get('manual_title')

        if api_result:
            title = api_result.get('name') or api_result.get('title', 'Desconhecido')
            # Tentar buscar nome do episódio
            season = parsed.get('season', 1)
            episode = parsed.get('episode', 1)
            ep_name = ''
            try:
                ep_name = self.api_client.get_episode_details(api_result['id'], season, episode) or ''
            except:
                pass
            template = self.settings.get('template')
        elif manual_title:
            title = manual_title
            ep_name = ''
            template = self.settings.get('template')
        else:
            return

        values = SafeDict({
            'titulo': title,
            'temporada': str(parsed.get('season', 1)).zfill(2),
            'episodio': str(parsed.get('episode', 1)).zfill(2),
            'nome_ep': ep_name,
            'ext': ext
        })
        proposed = sanitize_filename(template.format_map(values))
        proposed = re.sub(r'\s*-\s*\.', '.', proposed)
        if not proposed.endswith('.' + ext):
            proposed += '.' + ext

        if row < self.table.rowCount():
            self.table.item(row, 1).setText(proposed)
            self.table.setItem(row, 2, QTableWidgetItem("✅ Manual"))
            self.table.setItem(row, 3, QTableWidgetItem("100%"))
            self.files_data[row]['proposed'] = proposed
            self.files_data[row]['metadata'] = {'title': title}

    def open_settings(self):
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec():
            self.settings = dlg.get_settings()
            self.save_settings()
            self.api_client = TMDBClient(self.settings['tmdb_key'], self.settings.get('language', 'pt-BR'))

    def rename_selected(self):
        # Coleta linhas selecionadas, guardando o índice da linha
        selected = []
        for row in range(self.table.rowCount()):
            chk = self.table.cellWidget(row, 4)
            if chk and chk.isChecked():
                status_item = self.table.item(row, 2)
                # Não reprocessar arquivos já renomeados
                if status_item and '✅' in status_item.text():
                    continue
                # Pular se o nome proposto for igual ao nome original atual
                original_name = os.path.basename(self.files_data[row]['path'])
                proposed_name = self.table.item(row, 1).text()
                if original_name == proposed_name:
                    continue

                new_name = proposed_name
                original_path = self.files_data[row]['path']
                selected.append({
                    'original_path': original_path,
                    'new_name': new_name,
                    'row': row
                })

        if not selected:
            QMessageBox.information(self, "Nada a renomear", "Nenhum arquivo selecionado ou todos já estão com o nome correto.")
            return

        # Confirmação
        reply = QMessageBox.question(
            self, "Confirmar renomeação",
            f"Deseja renomear {len(selected)} arquivo(s)?\nEsta ação pode ser desfeita com o botão 'Desfazer'.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        # Renomear arquivos
        actions = self.renamer.rename_files(selected)
        renamed_count = 0
        for action in actions:
            if action.get('success'):
                row = action['row']
                # Atualizar path e nome original nos dados
                self.files_data[row]['path'] = action['to']
                self.files_data[row]['original'] = os.path.basename(action['to'])
                # Atualizar a coluna "Original" para refletir o novo nome
                self.table.item(row, 0).setText(os.path.basename(action['to']))
                self.table.setItem(row, 2, QTableWidgetItem("✅ Renomeado"))
                renamed_count += 1
            else:
                row = action['row']
                self.table.setItem(row, 2, QTableWidgetItem("❌ Falhou"))

        # Renomear pasta(s) de origem, se configurado e se houver sucesso
        if self.settings.get('rename_folders', True) and renamed_count > 0:
            self._rename_source_folders()

        self.status_bar.showMessage(f"{renamed_count} arquivo(s) renomeados com sucesso.")

    def rename_all(self):
        # Marca todos e chama rename_selected
        for row in range(self.table.rowCount()):
            chk = self.table.cellWidget(row, 4)
            if chk:
                chk.setChecked(True)
        self.rename_selected()

    def _rename_source_folders(self):
        """
        Verifica se os arquivos carregados vieram de pastas selecionadas pelo usuário.
        Se sim, renomeia essas pastas para o formato limpo.
        """
        folders_to_rename = {}
        for data in self.files_data:
            folder = os.path.dirname(data['path'])
            if folder not in folders_to_rename:
                parsed = data.get('parsed', {})
                metadata = data.get('metadata')
                title = metadata.get('title') if metadata else None
                title = title or parsed.get('title', '')
                title = title.replace('.', ' ').strip() if title else ''
                season = parsed.get('season')
                year = parsed.get('year')
                if title:
                    folders_to_rename[folder] = {
                        'title': title,
                        'season': season,
                        'year': year
                    }

        for folder, info in folders_to_rename.items():
            folder_basename = os.path.basename(folder)
            if '.' in folder_basename or any(t in folder_basename.upper()
                                             for t in ['WEB-DL', 'BLURAY', 'HDTV', 'DUAL', '1080', '720', '2160', 'HEVC', 'X264', 'X265']):
                new_folder = self.renamer.rename_folder(
                    folder,
                    title=info['title'],
                    season=info['season'],
                    year=info['year']
                )
                if new_folder:
                    for data in self.files_data:
                        if os.path.dirname(data['path']) == folder:
                            data['path'] = os.path.join(new_folder, os.path.basename(data['path']))

    def undo(self):
        reverted = self.undo_manager.undo()
        if reverted:
            for act in reverted:
                if os.path.isdir(act['from']):
                    # É uma pasta: atualizar todos os arquivos que estavam dentro dela
                    old_folder = act['to']
                    new_folder = act['from']
                    for data in self.files_data:
                        if data['path'].startswith(old_folder + os.sep):
                            data['path'] = data['path'].replace(old_folder, new_folder)
                            for row, d in enumerate(self.files_data):
                                if d['path'] == data['path']:
                                    self.table.item(row, 0).setText(os.path.basename(data['path']))
                                    break
                else:
                    # É um arquivo
                    for i, data in enumerate(self.files_data):
                        if data['path'] == act['to']:
                            self.files_data[i]['path'] = act['from']
                            self.files_data[i]['original'] = os.path.basename(act['from'])
                            self.table.item(i, 0).setText(os.path.basename(act['from']))
                            self.table.setItem(i, 2, QTableWidgetItem("↩️ Revertido"))
                            break
            self.status_bar.showMessage("Última operação desfeita.")
        else:
            self.status_bar.showMessage("Nada para desfazer.")

    def load_settings(self):
        import json
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        settings_file = os.path.join(project_root, 'config', 'settings.json')
        default = {
            'tmdb_key': '',
            'language': 'pt-BR',
            'template': '{titulo} - S{temporada}E{episodio} - {nome_ep}.{ext}',
            'movie_template': '{titulo} ({ano}).{ext}',
            'anime_template': '{titulo} - Episódio {episodio}.{ext}',
            'watch_folder': '',
            'create_subfolders': False,
            'rename_folders': True
        }
        if os.path.exists(settings_file):
            try:
                with open(settings_file, 'r', encoding='utf-8') as f:
                    loaded = json.load(f)
                    default.update(loaded)
            except Exception as e:
                logging.error(f"Erro ao carregar settings: {e}")
        return default

    def save_settings(self):
        import json
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        settings_file = os.path.join(project_root, 'config', 'settings.json')
        os.makedirs(os.path.dirname(settings_file), exist_ok=True)
        with open(settings_file, 'w', encoding='utf-8') as f:
            json.dump(self.settings, f, indent=2)
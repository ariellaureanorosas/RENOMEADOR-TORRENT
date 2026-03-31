import os
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QListWidget, QListWidgetItem,
                             QDialogButtonBox, QRadioButton, QButtonGroup, QCheckBox)
from PyQt6.QtCore import Qt

class ManualSearchDialog(QDialog):
    """
    Diálogo de fallback manual. Aparece só quando a busca automática falha.
    Permite ao usuário:
    1. Digitar o título correto para nova busca
    2. Definir um padrão de renomeação manual para esse arquivo
    3. Aplicar o mesmo padrão a todos os arquivos "não encontrados"
    """
    def __init__(self, original_filename, detected_title, api_client, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Busca Manual — Arquivo não encontrado")
        self.setMinimumWidth(600)
        self.api_client = api_client
        self.settings = settings
        self.original_filename = original_filename
        self.result = None  # será preenchido com o item selecionado
        self.init_ui(detected_title)

    def init_ui(self, detected_title):
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel(f"<b>Arquivo:</b> {self.original_filename}"))
        layout.addWidget(QLabel(f"<b>Título detectado:</b> {detected_title}"))
        layout.addWidget(QLabel("Não foi possível encontrar automaticamente. Tente buscar manualmente:"))

        # Campo de busca
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit(detected_title)
        self.search_input.returnPressed.connect(self.do_search)
        self.btn_search = QPushButton("Buscar")
        self.btn_search.clicked.connect(self.do_search)
        search_layout.addWidget(self.search_input)
        search_layout.addWidget(self.btn_search)
        layout.addLayout(search_layout)

        # Tipo de busca
        type_layout = QHBoxLayout()
        self.rb_tv = QRadioButton("Série")
        self.rb_tv.setChecked(True)
        self.rb_movie = QRadioButton("Filme")
        type_layout.addWidget(self.rb_tv)
        type_layout.addWidget(self.rb_movie)
        type_layout.addStretch()
        layout.addLayout(type_layout)

        # Resultados
        self.results_list = QListWidget()
        self.results_list.itemDoubleClicked.connect(self.accept)
        layout.addWidget(self.results_list)

        # Opção: aplicar título manual sem API
        layout.addWidget(QLabel("— ou —"))
        manual_layout = QHBoxLayout()
        manual_layout.addWidget(QLabel("Renomear como:"))
        self.manual_name_input = QLineEdit()
        self.manual_name_input.setPlaceholderText("Ex: Todo Mundo Odeia o Chris")
        manual_layout.addWidget(self.manual_name_input)
        layout.addLayout(manual_layout)

        # Checkbox "aplicar a todos não encontrados"
        self.apply_all_check = QCheckBox("Aplicar mesma série a TODOS os arquivos 'Não encontrado'")
        layout.addWidget(self.apply_all_check)

        # Botões
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def do_search(self):
        query = self.search_input.text().strip()
        if not query:
            return
        self.results_list.clear()
        if self.rb_tv.isChecked():
            results = self.api_client.search_tv(query)
        else:
            results = self.api_client.search_movie(query)

        for r in results[:10]:
            name = r.get('name') or r.get('title', '?')
            year = (r.get('first_air_date') or r.get('release_date') or '')[:4]
            item = QListWidgetItem(f"{name} ({year})")
            item.setData(Qt.ItemDataRole.UserRole, r)
            self.results_list.addItem(item)

    def get_selected(self):
        """Retorna (resultado_api_ou_none, titulo_manual, aplicar_a_todos)."""
        # Se selecionou da lista
        selected = self.results_list.currentItem()
        if selected:
            return selected.data(Qt.ItemDataRole.UserRole), None, self.apply_all_check.isChecked()
        # Se digitou manualmente
        manual = self.manual_name_input.text().strip()
        if manual:
            return None, manual, self.apply_all_check.isChecked()
        return None, None, False
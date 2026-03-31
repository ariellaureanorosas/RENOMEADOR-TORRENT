from PyQt6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QLineEdit, QComboBox, QCheckBox, QDialogButtonBox

class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configurações")
        self.settings = settings.copy()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.key_edit = QLineEdit(self.settings.get('tmdb_key', ''))
        form.addRow("Chave da API TMDB:", self.key_edit)

        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["pt-BR", "en-US"])
        self.lang_combo.setCurrentText(self.settings.get('language', 'pt-BR'))
        form.addRow("Idioma:", self.lang_combo)

        self.template_edit = QLineEdit(self.settings.get('template', '{titulo} - S{temporada}E{episodio} - {nome_ep}.{ext}'))
        form.addRow("Template (séries):", self.template_edit)

        self.movie_template_edit = QLineEdit(self.settings.get('movie_template', '{titulo} ({ano}).{ext}'))
        form.addRow("Template (filmes):", self.movie_template_edit)

        self.anime_template_edit = QLineEdit(self.settings.get('anime_template', '{titulo} - Episódio {episodio}.{ext}'))
        form.addRow("Template (animes):", self.anime_template_edit)

        self.subfolder_check = QCheckBox()
        self.subfolder_check.setChecked(self.settings.get('create_subfolders', False))
        form.addRow("Criar subpastas por série:", self.subfolder_check)

        # Checkbox para renomear pastas de origem
        self.rename_folder_check = QCheckBox()
        self.rename_folder_check.setChecked(self.settings.get('rename_folders', True))
        form.addRow("Renomear pastas de origem:", self.rename_folder_check)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_settings(self):
        return {
            'tmdb_key': self.key_edit.text(),
            'language': self.lang_combo.currentText(),
            'template': self.template_edit.text(),
            'movie_template': self.movie_template_edit.text(),
            'anime_template': self.anime_template_edit.text(),
            'create_subfolders': self.subfolder_check.isChecked(),
            'rename_folders': self.rename_folder_check.isChecked()
        }
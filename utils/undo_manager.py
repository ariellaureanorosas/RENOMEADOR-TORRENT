import os
import logging

class UndoManager:
    def __init__(self, max_steps=10):
        self.history = []
        self.max_steps = max_steps

    def push(self, actions):
        """Adiciona uma lista de ações ao histórico."""
        self.history.append(actions)
        if len(self.history) > self.max_steps:
            self.history.pop(0)

    def undo(self):
        """
        Desfaz a última operação (lista de renomeações).
        Retorna a lista de ações que foram revertidas com sucesso,
        ou uma lista vazia se não houver ações.
        """
        if not self.history:
            return []
        actions = self.history.pop()
        reverted = []
        # Reverte na ordem inversa
        for act in reversed(actions):
            try:
                os.rename(act['to'], act['from'])
                logging.info(f"Undo: {act['to']} -> {act['from']}")
                reverted.append(act)
            except Exception as e:
                logging.error(f"Falha no undo de {act['to']}: {e}")
                # Para no primeiro erro? Vou parar e retornar o que conseguiu.
                break
        return reverted
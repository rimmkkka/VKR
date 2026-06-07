# base_game.py
class BaseGame:
    def __init__(self, players, options=None):
        self.players = players  # dict client_id -> {id, name}
        self.options = options or {}

    def start(self):
        raise NotImplementedError

    def handle_action(self, player_id, payload):
        raise NotImplementedError

    def public_state(self):
        raise NotImplementedError

    def private_view_for(self, player_id):
        return None
